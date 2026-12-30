"""Server locale per la pagina dei clic. Ascolta solo su questo computer."""
import json
import os
import socketserver
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

from . import app
from .media import MediaError, extract_frames, frame_size
from .session import Session, SessionError, runs, save_marks, zero_report
from .timing import crossing_time, line_distance, local_time

PAGE = Path(__file__).with_name("page.html")
AROUND = 12      # fotogrammi preparati prima e dopo quello richiesto
MAX_GAP = 3      # distanza massima tra i due clic sul petto
SECTIONS = ("contatti", "linee", "fischi_esclusi", "passaggi")


class Refused(Exception):
    """Clic non valido: il messaggio va mostrato a chi usa la pagina."""


class Desk:
    """Una giornata aperta nella pagina: clic, fischi, passaggi probabili."""

    def __init__(self, session: Session):
        self.session = session
        self.lock = threading.RLock()
        self.marks, self.notices = app.open_marks(session)
        self.whistles = {lap: app.find_lap_whistles(session, lap) for lap in session.order}
        self._calibrate()
        self.videos = app.all_videos(session)
        self.ids = {name: app.file_id(p) for name, p in self.videos.items()}
        self.sizes = {name: frame_size(app.video(p)) for name, p in self.videos.items()}
        self.cache = session.folder / ".cache"
        self.candidates_file = self.cache / "candidati.json"
        try:
            saved = json.loads(self.candidates_file.read_text())
            self.candidates = saved["candidati"] if saved["video"] == self.ids else {}
        except (FileNotFoundError, json.JSONDecodeError, KeyError, TypeError):
            self.candidates = {}
        self.progress = {"attivo": False, "fatti": 0, "totale": 0}
        self.version = 0        # cambia con linee e fischi: una ricerca più vecchia non vale
        self.search_again = False

    def _calibrate(self) -> None:
        self.delays = app.calibrations(self.session, self.marks)
        self.offsets = {phone: sum(ks) / len(ks) for phone, ks in self.delays.items()}
        self.doubtful = app.uncertain(self.delays)

    # --- lettura ---

    def frame(self, name: str, index: int) -> bytes:
        v = app.video(self.videos[name])
        if not 0 <= index < len(v.times):
            raise KeyError(index)
        folder = self.cache / f"{name}-{self.ids[name]}"
        path = folder / f"{index:06d}.jpg"
        if not path.exists():
            extract_frames(v, max(0, index - AROUND), 2 * AROUND + 1, folder)
        return path.read_bytes()

    def state(self) -> dict:
        with self.lock:
            s = self.session
            result = {
                "data": s.date, "zero": s.is_zero, "distanze": s.line_m, "telefoni": s.phones,
                "video": {name: {"n": len(app.video(p).times), "fps": round(app.video(p).fps, 1),
                                 "larghezza": self.sizes[name][0], "altezza": self.sizes[name][1]}
                          for name, p in self.videos.items()},
                "calibrazione": [self._claps(phone, p) for phone, paths in s.calibration.items() for p in paths],
                "ritardi": {phone: [round(k * 1000, 1) for k in ks] for phone, ks in self.delays.items()},
                "ritardi_incerti": sorted(self.doubtful), "avvisi": self.notices,
                "giri": [self._lap(lap) for lap in s.order],
                "linee": self.marks.get("linee", {}), "passaggi": self.marks.get("passaggi", {}),
                "candidati": dict(self.candidates), "avanzamento": dict(self.progress)}
            if s.is_zero:
                passes = [t for lap in s.order for t in self._common(lap).values()]
                ok, text = zero_report(passes, "".join(s.videos[next(iter(s.order))]))
                result["esito_zero"] = {"ok": ok, "testo": text}
            return result

    def _claps(self, phone: str, path: Path) -> dict:
        return {"id": path.stem, "telefono": phone, "clic": self.marks.get("contatti", {}).get(path.stem, {}),
                "battiti": [self._index(f"calibrazione/{path.stem}", t) for t in app.claps(path)]}

    def _index(self, name: str, t: float) -> int:
        times = app.video(self.videos[name]).times
        return min(int(np.searchsorted(times, t)), len(times) - 1)

    def _common(self, lap: str) -> dict:
        return app.common_times(self.session, self.marks, lap, self.whistles[lap], self.offsets)

    def _players(self, lap: str) -> list[tuple[int, str]]:
        return runs(self.session, self.marks, lap, next(iter(self.whistles[lap].values())))

    def _lap(self, lap: str) -> dict:
        heard = self.whistles[lap]
        ref = app.reference(heard)
        lags = {line: next((b - a for a, b in zip(heard[ref], times) if b is not None), None)
                for line, times in heard.items() if line != ref}
        out = {"nome": lap, "atleti": self.session.order[lap], "linee": list(heard), "fischi": heard,
               "riferimento": ref, "sfasamenti": lags,
               "fischi_i": {line: [None if t is None else self._index(f"{lap}/{line}", t) for t in times]
                            for line, times in heard.items()},
               "esclusi": self.marks.get("fischi_esclusi", {}).get(lap, []), "errore": None, "giocatori": [], "righe": []}
        try:
            out["giocatori"] = [{"n": n, "atleta": name} for n, name in self._players(lap)]
            if not self.session.is_zero:
                out["righe"] = [{"atleta": r.athlete, "primo": r.first, "secondo": r.second, "totale": r.total, "nota": r.note}
                                for r in app.lap_rows(self.session, self.marks, lap, heard, self.offsets, self.doubtful)]
        except SessionError as e:
            out["errore"] = str(e)
        return out

    # --- clic ---

    def set_mark(self, section, key, value) -> None:
        with self.lock:
            if section not in SECTIONS or not isinstance(key, str):
                raise Refused("Dato sconosciuto")
            if value is not None:
                try:
                    getattr(self, f"_check_{section}")(key, value)
                except (KeyError, TypeError, IndexError, AttributeError) as e:
                    raise Refused(f"Clic non valido: {e}") from None
                except ValueError as e:
                    raise Refused(str(e)) from None
            marks = json.loads(json.dumps(self.marks))
            if value is None:
                marks.get(section, {}).pop(key, None)
            else:
                marks.setdefault(section, {})[key] = value
            if section == "linee":
                self._drop_broken(marks, key)
                self._forget(key.split("/")[0], key.split("/")[1])
            elif section == "fischi_esclusi":
                self._forget(key, "A")
            marks["video"] = {**marks.get("video", {}), **self.ids}
            save_marks(self.session.folder, marks)
            self.marks = marks
            if section == "contatti":
                self._calibrate()
            elif section != "passaggi":
                self.start_search()

    def _split(self, key: str) -> tuple[str, str, int]:
        lap, line, n = key.split("/")
        if not 0 <= int(n) < len(self.whistles[lap][line]):
            raise Refused("Questo fischio non esiste")
        return lap, line, int(n)

    def _check_passaggi(self, key, value):
        lap, line, n = self._split(key)
        if value == {"mancante": True}:
            return
        a, b = value["prima"], value["dopo"]
        times = app.video(self.videos[f"{lap}/{line}"]).times
        if not 0 <= a["i"] < b["i"] < len(times) or b["i"] - a["i"] > MAX_GAP:
            raise Refused(f"I due clic devono stare su due fotogrammi vicini, al massimo a {MAX_GAP} di distanza")
        drawn = app.line_at(self.marks, lap, line, n)
        if drawn is None:
            raise Refused("Prima disegna la linea di questo video")
        heard = self.whistles[lap]
        if heard[line][n] is None:
            raise Refused("Su questo telefono il fischio non si riconosce: segna il passaggio come mancante")
        t = app.passage(self.session, self.marks, lap, line, n, value, heard, self.offsets)
        if not 0 < t < app.turn_length(self.marks, lap, n, heard):
            raise Refused("Questo passaggio è fuori dal turno del giocatore: prima del suo fischio o dopo il "
                          "successivo. Controlla giocatore e fotogramma")

    def _check_linee(self, key, value):
        lap, line = key.split("/")
        count = len(self.whistles[lap][line])
        if not value:
            raise Refused("Mancano i punti della linea")
        for entry in value:
            a, b = entry["punti"]
            line_distance((0, 0), (tuple(a), tuple(b)))
            if not 0 <= entry["da_fischio"] < max(count, 1):
                raise Refused("Questo fischio non esiste")

    def _check_fischi_esclusi(self, key, value):
        count = len(next(iter(self.whistles[key].values())))
        if not all(isinstance(i, int) and 0 <= i < count for i in value):
            raise Refused("Questo fischio non esiste")

    def _check_contatti(self, key, value):
        times = app.video(self.videos[f"calibrazione/{key}"]).times
        if not all(int(n) >= 0 and isinstance(i, int) and 0 < i < len(times) for n, i in value.items()):
            raise Refused("Questo fotogramma non esiste")

    @staticmethod
    def _drop_broken(marks: dict, video: str) -> None:
        """Linea ridisegnata: toglie i clic che non le stanno più ai due lati."""
        lap, line = video.split("/")
        for key, m in list(marks.get("passaggi", {}).items()):
            if key.startswith(video + "/") and "prima" in m:
                drawn = app.line_at(marks, lap, line, int(key.rsplit("/", 1)[1]))
                try:
                    crossing_time(0, (m["prima"]["x"], m["prima"]["y"]), 1, (m["dopo"]["x"], m["dopo"]["y"]), drawn)
                except (TypeError, ValueError):
                    del marks["passaggi"][key]

    def _forget(self, lap: str, first_line: str) -> None:
        """I passaggi probabili dipendono dalla linea e da quelle precedenti."""
        self.version += 1
        self.candidates = {k: c for k, c in self.candidates.items()
                           if k.split("/")[0] != lap or k.split("/")[1] < first_line}

    # --- ricerca dei passaggi ---

    def start_search(self) -> None:
        with self.lock:
            self.search_again = True
            if not self.progress["attivo"]:
                self.progress = {"attivo": True, "fatti": 0, "totale": 0}
                threading.Thread(target=self._search, daemon=True).start()

    def _search(self) -> None:
        """Cerca finché linee e fischi non cambiano più."""
        try:
            while True:
                with self.lock:
                    if not self.search_again:
                        self.progress["attivo"] = False
                        return
                    self.search_again, version, jobs = False, self.version, self._jobs()
                    self.progress = {"attivo": True, "fatti": 0, "totale": sum(len(self.whistles[lap]) for lap, _ in jobs)}
                for lap, n in jobs:
                    previous = None
                    for line in self.whistles[lap]:
                        if self.version == version:
                            previous = self._search_one(lap, line, n, previous, version)
                            with self.lock:
                                self.progress["fatti"] += 1
                self._save_candidates()
        except (MediaError, OSError) as e:
            self.notices = [*self.notices, f"Ricerca dei passaggi interrotta: {e}"]
        finally:
            with self.lock:
                self.progress["attivo"] = False

    def _jobs(self) -> list[tuple[str, int]]:
        jobs = []
        for lap in self.session.order:
            try:
                jobs += [(lap, n) for n, _ in self._players(lap)]
            except SessionError:
                continue  # numeri diversi: la pagina mostra già il messaggio
        return jobs

    def _save_candidates(self) -> None:
        with self.lock:
            self.cache.mkdir(exist_ok=True)
            tmp = self.candidates_file.with_suffix(".tmp")
            tmp.write_text(json.dumps({"video": self.ids, "candidati": self.candidates}))
            os.replace(tmp, self.candidates_file)

    def _search_one(self, lap: str, line: str, n: int, previous: float | None, version: int) -> float | None:
        """Cerca un passaggio e restituisce il suo istante, utile per la linea dopo."""
        key, heard = f"{lap}/{line}/{n}", self.whistles[lap]
        with self.lock:
            marks, offsets, known = self.marks, self.offsets, self.candidates.get(key)
        whistle, drawn = heard[line][n], app.line_at(marks, lap, line, n)
        if whistle is None or drawn is None:
            return previous
        if known is None:
            try:
                found = app.find_candidate(self.session, marks, lap, line, n, heard, offsets, previous)
            except MediaError:
                found = None
            index = found
            if index is None:  # non trovato: si parte dal punto più sensato
                start = local_time(previous or 0, whistle, offsets.get(self.session.phones[line], 0),
                                   self.session.whistle_m[line], self.session.temperature)
                times = app.video(self.videos[f"{lap}/{line}"]).times
                index = min(int(np.searchsorted(times, start)), len(times) - 1)
            known = {"i": index, "trovato": found is not None}
            with self.lock:
                if self.version == version:  # altrimenti il risultato è già vecchio
                    self.candidates[key] = known
        if not known["trovato"]:
            return previous
        return app.to_common(self.session, lap, line, n, known["i"], heard, offsets)


class Handler(BaseHTTPRequestHandler):
    desk: Desk

    def log_message(self, *args):
        pass

    def _send(self, code: int, body, kind="application/json; charset=utf-8", cache="no-store") -> None:
        raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", cache)
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError, ConnectionResetError):
            pass  # la pagina ha già chiesto altro

    def _local(self) -> bool:
        # Un sito aperto nel browser non deve poter usare questo server.
        if self.headers.get("Host", "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost"):
            return True
        self._send(403, {"errore": "Accesso non consentito"})
        return False

    def do_GET(self):
        if not self._local():
            return
        url = urlparse(self.path)
        if url.path == "/":
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/stato":
            self._send(200, self.desk.state())
        elif url.path == "/api/fotogramma":
            query = parse_qs(url.query)
            try:
                body = self.desk.frame(query["video"][0], int(query["i"][0]))
            except (KeyError, ValueError):
                self._send(404, {"errore": "Fotogramma inesistente"})
            except MediaError as e:
                self._send(500, {"errore": str(e)})
            else:
                self._send(200, body, "image/jpeg", "max-age=3600")
        else:
            self._send(404, {"errore": "Pagina inesistente"})

    def do_POST(self):
        if not self._local():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._send(415, {"errore": "Serve JSON"})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if self.path == "/api/marcature":
                self.desk.set_mark(body.get("sezione"), body.get("chiave"), body.get("valore"))
            elif self.path == "/api/cerca":
                self.desk.start_search()
            elif self.path == "/api/risultati":
                with self.desk.lock:
                    out = app.write_results(self.desk.session, self.desk.marks, self.desk.whistles)
                return self._send(200, {"percorso": str(out.resolve())})
            else:
                return self._send(404, {"errore": "Pagina inesistente"})
        except (Refused, json.JSONDecodeError, AttributeError) as e:
            return self._send(400, {"errore": str(e)})
        except SessionError as e:
            return self._send(409, {"errore": str(e)})
        except (MediaError, OSError) as e:
            return self._send(500, {"errore": str(e)})
        self._send(200, self.desk.state())


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # HTTPServer cerca il nome del computer nel DNS: su macOS può bloccare per secondi.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def make_server(session: Session, port: int = 0) -> ThreadingHTTPServer:
    handler = type("SessionHandler", (Handler,), {"desk": Desk(session)})
    return LocalServer(("127.0.0.1", port), handler)
