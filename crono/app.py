"""Mette insieme video, fischi e clic. Comandi da Terminale."""
import argparse
import re
import shutil
import sys
import webbrowser
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np

from .detect import align, envelope, find_claps, find_crossing, find_whistles
from .media import MediaError, Video, frame_size, probe, read_audio, read_strip, save_photo
from .session import (LINES, MARKS, Row, Session, SessionError, load_marks, load_session, make_row,
                      runs, save_marks, write_csv, zero_report)
from .timing import Line, av_offset, common_time, crossing_time, line_distance, local_time

CLAP_DISTANCE_M = 1.0
MIN_CLAPS = 5
MAX_CALIBRATION_GAP = 0.005
SEARCH_FIRST = (0, 40)   # secondi dal fischio, sulla linea A
SEARCH_ALONE = (0, 50)   # senza un passaggio precedente
SEARCH_NEXT = (-1, 10)   # secondi dal passaggio sulla linea precedente

Whistles = dict[str, list[float | None]]


@lru_cache(maxsize=64)
def _probe(path: Path, _mtime: int) -> Video:
    return probe(path)


def video(path: Path) -> Video:
    return _probe(path, path.stat().st_mtime_ns)


@lru_cache(maxsize=16)
def _claps(path: Path, _mtime: int) -> tuple[float, ...]:
    return tuple(find_claps(read_audio(path)))


def claps(path: Path) -> tuple[float, ...]:
    return _claps(path, path.stat().st_mtime_ns)


def find_lap_whistles(session: Session, lap: str) -> Whistles:
    """Istanti dei fischi in ogni video, None dove un telefono non li ha sentiti.

    Fa fede il telefono che ne ha sentiti di più: gli altri possono essersi fermati prima.
    """
    envs = {line: envelope(read_audio(path)) for line, path in session.videos[lap].items()}
    groups = {line: find_whistles(env) for line, env in envs.items()}
    ref = max(groups, key=lambda line: len(groups[line]))
    return {line: groups[line] if line == ref else align(envs[ref], env, groups[ref]) for line, env in envs.items()}


def reference(heard: Whistles) -> str:
    """La linea che ha sentito tutti i fischi."""
    return next(line for line, times in heard.items() if None not in times)


def calibrations(session: Session, marks: dict) -> dict[str, list[float]]:
    """Ritardo audio di ogni telefono, un valore per ogni video dei battiti."""
    result = {}
    for phone, paths in session.calibration.items():
        for path in paths:
            clicked = marks.get("contatti", {}).get(path.stem, {})
            heard, times = claps(path), video(path).times
            # il contatto avviene tra il primo fotogramma a mani unite e quello prima
            pairs = [((times[i - 1] + times[i]) / 2, heard[int(n)]) for n, i in clicked.items()
                     if int(n) < len(heard) and 0 < i < len(times)]
            if len(pairs) >= MIN_CLAPS:
                contacts, onsets = zip(*pairs)
                result.setdefault(phone, []).append(
                    av_offset(contacts, onsets, CLAP_DISTANCE_M, session.temperature))
    return result


def phone_offsets(session: Session, marks: dict) -> dict[str, float]:
    return {phone: sum(ks) / len(ks) for phone, ks in calibrations(session, marks).items()}


def uncertain(values: dict[str, list[float]]) -> set[str]:
    """Telefoni con due calibrazioni troppo diverse tra loro."""
    return {phone for phone, ks in values.items() if max(ks) - min(ks) > MAX_CALIBRATION_GAP}


def line_at(marks: dict, lap: str, line: str, n: int) -> Line | None:
    """La linea disegnata più di recente, prima del fischio n."""
    drawn = [e for e in marks.get("linee", {}).get(f"{lap}/{line}", []) if e["da_fischio"] <= n]
    if not drawn:
        return None
    a, b = max(drawn, key=lambda e: e["da_fischio"])["punti"]
    return tuple(a), tuple(b)


def turn_length(marks: dict, lap: str, n: int, whistles: Whistles) -> float:
    """Secondi tra il fischio n e il successivo ancora valido."""
    times, excluded = whistles[reference(whistles)], marks.get("fischi_esclusi", {}).get(lap, [])
    return next((t - times[n] for i, t in enumerate(times) if i > n and i not in excluded), float("inf"))


def find_candidate(session: Session, marks: dict, lap: str, line: str, n: int, whistles: Whistles,
                   offsets: dict[str, float], previous: float | None) -> int | None:
    """Fotogramma probabile del passaggio. previous = istante sulla linea precedente."""
    drawn, whistle = line_at(marks, lap, line, n), whistles[line][n]
    if drawn is None or whistle is None:
        return None
    if previous is not None:
        start, end = previous + SEARCH_NEXT[0], previous + SEARCH_NEXT[1]
    else:
        start, end = SEARCH_FIRST if line == "A" else SEARCH_ALONE
    end = min(end, turn_length(marks, lap, n, whistles))
    v = video(session.videos[lap][line])
    clock = (whistle, offsets.get(session.phones[line], 0.0), session.whistle_m[line], session.temperature)
    first, last = np.searchsorted(v.times, [local_time(start, *clock), local_time(end, *clock)])
    if last - first < 2:
        return None
    center = (drawn[0][0] + drawn[1][0]) / 2 / frame_size(v)[0]
    found = find_crossing(read_strip(v, int(first), int(last - first), center))
    return None if found is None else int(first) + found


def to_common(session: Session, lap: str, line: str, n: int, index: int, whistles: Whistles,
              offsets: dict[str, float]) -> float:
    """Istante di un fotogramma in secondi dal fischio n."""
    return common_time(float(video(session.videos[lap][line]).times[index]), whistles[line][n],
                       offsets.get(session.phones[line], 0.0), session.whistle_m[line], session.temperature)


def passage(session: Session, marks: dict, lap: str, line: str, n: int, mark: dict, whistles: Whistles,
            offsets: dict[str, float]) -> float | None:
    """Istante del passaggio in secondi dal fischio n. None se manca qualcosa."""
    whistle, drawn = whistles[line][n], line_at(marks, lap, line, n)
    if whistle is None or drawn is None or "prima" not in mark or "dopo" not in mark:
        return None
    times, a, b = video(session.videos[lap][line]).times, mark["prima"], mark["dopo"]
    x = crossing_time(float(times[a["i"]]), (a["x"], a["y"]), float(times[b["i"]]), (b["x"], b["y"]), drawn)
    return common_time(x, whistle, offsets.get(session.phones[line], 0.0), session.whistle_m[line], session.temperature)


def lap_passages(session: Session, marks: dict, lap: str, whistles: Whistles,
                 offsets: dict[str, float]) -> tuple[dict[int, dict[str, float]], dict[int, list[str]]]:
    """Per ogni fischio, gli istanti sulle linee cliccate e le linee fuori turno.

    Un passaggio prima del proprio fischio o dopo il successivo è di un altro giocatore: non si usa.
    """
    good: dict[int, dict[str, float]] = {}
    wrong: dict[int, list[str]] = {}
    for line, heard in whistles.items():
        for n in range(len(heard)):
            t = passage(session, marks, lap, line, n, marks.get("passaggi", {}).get(f"{lap}/{line}/{n}", {}), whistles, offsets)
            if t is None:
                continue
            if 0 < t < turn_length(marks, lap, n, whistles):
                good.setdefault(n, {})[line] = t
            else:
                wrong.setdefault(n, []).append(line)
    return good, wrong


def common_times(session: Session, marks: dict, lap: str, whistles: Whistles,
                 offsets: dict[str, float]) -> dict[int, dict[str, float]]:
    """Passaggi buoni di ogni fischio non escluso."""
    excluded = marks.get("fischi_esclusi", {}).get(lap, [])
    return {n: t for n, t in lap_passages(session, marks, lap, whistles, offsets)[0].items() if n not in excluded}


def lap_rows(session: Session, marks: dict, lap: str, whistles: Whistles, offsets: dict[str, float],
             doubtful: set[str] = frozenset()) -> list[Row]:
    common, wrong = lap_passages(session, marks, lap, whistles, offsets)
    rows = []
    for order, (n, athlete) in enumerate(runs(session, marks, lap, next(iter(whistles.values()))), 1):
        times = common.get(n, {})
        phones = [session.phones[line] for line in LINES if line in times]
        notes = [f"{label}: {', '.join(names)}" for label, names in (
            ("fuori turno", wrong.get(n, [])),
            ("senza calibrazione", [p for p in phones if p not in offsets]),
            ("calibrazione incerta", [p for p in phones if p in doubtful])) if names]
        rows.append(make_row(lap, order, athlete, times, "; ".join(notes)))
    return rows


def all_videos(session: Session) -> dict[str, Path]:
    found = {f"{lap}/{line}": p for lap, lines in session.videos.items() for line, p in lines.items()}
    return found | {f"calibrazione/{p.stem}": p for paths in session.calibration.values() for p in paths}


def file_id(path: Path) -> str:
    return f"{path.stat().st_size}-{len(video(path).times)}"


def open_marks(session: Session) -> tuple[dict, list[str]]:
    """Clic salvati. Quelli fatti su un video poi sostituito non valgono più: si mettono da parte."""
    marks, videos = load_marks(session.folder), all_videos(session)
    known = marks.get("video", {})
    changed = [name for name, path in videos.items() if name in known and known[name] != file_id(path)]
    if not changed:
        return marks, []
    backup = session.folder / f"marcature-{datetime.now():%Y%m%d-%H%M%S}.json"
    shutil.copy(session.folder / MARKS, backup)
    for name in changed:
        group, item = name.split("/")
        marks.get("linee", {}).pop(name, None)
        marks.get("contatti", {}).pop(item, None)
        marks.get("fischi_esclusi", {}).pop(group, None)
        # i fischi possono essere altri: cade la numerazione di tutto il giro
        marks["linee"] = {k: v for k, v in marks.get("linee", {}).items() if k.split("/")[0] != group or len(v) == 1}
        marks["passaggi"] = {k: v for k, v in marks.get("passaggi", {}).items() if k.split("/")[0] != group}
        known[name] = file_id(videos[name])
    save_marks(session.folder, marks)
    return marks, [f"Video cambiati dopo i clic: {', '.join(changed)}. I clic di quei giri vanno rifatti. "
                   f"Quelli vecchi sono in {backup.name}"]


def write_results(session: Session, marks: dict, whistles: dict[str, Whistles] | None = None) -> Path:
    if session.is_zero:
        raise SessionError("Questa è una prova dello zero: usa «python -m crono zero»")
    offsets, doubtful = phone_offsets(session, marks), uncertain(calibrations(session, marks))
    rows, photos = [], []
    for lap in session.order:
        heard = whistles[lap] if whistles else find_lap_whistles(session, lap)
        rows += lap_rows(session, marks, lap, heard, offsets, doubtful)
        for order, (n, athlete) in enumerate(runs(session, marks, lap, next(iter(heard.values()))), 1):
            for line in heard:
                mark, drawn = marks.get("passaggi", {}).get(f"{lap}/{line}/{n}", {}), line_at(marks, lap, line, n)
                if drawn and "prima" in mark and "dopo" in mark:
                    near = min(mark["prima"], mark["dopo"], key=lambda m: abs(line_distance((m["x"], m["y"]), drawn)))
                    name = re.sub(r"[^\w-]+", "_", athlete)
                    photos.append((session.videos[lap][line], near["i"], drawn, f"{lap}-{order:02d}-{name}-{line}.jpg"))
    out = session.folder / "risultati.csv"
    write_csv(rows, session, out)
    for path, index, drawn, name in photos:
        save_photo(video(path), index, drawn, session.folder / "foto" / name)
    return out


def check(session: Session) -> tuple[list[str], list[str]]:
    errors, warnings = [], []
    files = [(f"{lap}/{p.name}", line, p) for lap, found in session.videos.items() for line, p in found.items()]
    files += [(f"calibrazione/{p.name}", None, p) for paths in session.calibration.values() for p in paths]
    for name, line, path in files:
        try:
            v = video(path)
        except MediaError as e:
            errors.append(str(e))
            continue
        if not v.audio_duration:
            errors.append(f"{name}: manca l'audio, i fischi non si possono sentire")
        elif abs(v.audio_duration - v.duration) > 1:
            errors.append(f"{name}: audio di {v.audio_duration:.0f} s e immagini di {v.duration:.0f} s, "
                          "video rallentato o incompleto. Usa la modalità Video normale")
        if line in ("A", "C") and v.fps < 50:
            warnings.append(f"{name}: solo {v.fps:.0f} fotogrammi al secondo, su questa linea ne servono almeno 60")
    if not errors:
        values = calibrations(session, load_marks(session.folder))
        for phone in dict.fromkeys(session.phones[line] for found in session.videos.values() for line in found):
            ks = values.get(phone, [])
            if not ks:
                warnings.append(f"{phone}: senza calibrazione, mancano i clic sui battiti di mani")
            elif phone in uncertain(values):
                warnings.append(f"{phone}: le due calibrazioni differiscono di {(max(ks) - min(ks)) * 1000:.0f} ms, rifai la prova 2")
    return errors, warnings


def _print_whistles(session: Session) -> None:
    for lap in session.order:
        found = find_lap_whistles(session, lap)
        ref = reference(found)
        print(f"{lap}: {len(found[ref])} fischi, {len(session.order[lap])} giocatori")
        for line, heard in found.items():
            both = [b - a for a, b in zip(found[ref], heard) if b is not None]
            if line != ref:
                lag = f", spostato di {both[0]:+.1f} s rispetto a {ref}" if both else ""
                print(f"  {line}: riconosciuti {len(both)} su {len(heard)}{lag}")


def _zero(session: Session) -> int:
    marks, notices = open_marks(session)
    for text in notices:
        print(f"Attenzione: {text}")
    offsets, passes = phone_offsets(session, marks), []
    for lap in session.order:
        passes += common_times(session, marks, lap, find_lap_whistles(session, lap), offsets).values()
    ok, text = zero_report(passes, "".join(session.videos[next(iter(session.order))]))
    print(text)
    return 0 if ok else 1


def _open(session: Session) -> int:
    from .server import make_server  # qui per evitare un import circolare
    print("Ascolto i fischi nei video, un momento...")
    server = make_server(session)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Pagina aperta su {url}\nPer chiudere premi Ctrl+C: i clic sono già salvati.")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nChiuso.")
    finally:
        server.server_close()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m crono", description="Tempi degli sprint dai video di 3 telefoni")
    parser.add_argument("comando", choices=("controlla", "apri", "zero"),
                        help="controlla = verifica i video, apri = pagina per i clic, zero = esito della prova dello zero")
    parser.add_argument("cartella", type=Path, help="cartella della giornata, con sessione.json")
    args = parser.parse_args(argv)
    try:
        session = load_session(args.cartella)
        if args.comando == "zero":
            return _zero(session)
        errors, warnings = check(session)
        for text in warnings:
            print(f"Attenzione: {text}")
        for text in errors:
            print(f"Errore: {text}", file=sys.stderr)
        if errors:
            return 1
        if args.comando == "controlla":
            _print_whistles(session)
            return 0
        return _open(session)
    except (SessionError, MediaError) as e:
        print(f"Errore: {e}", file=sys.stderr)
        return 1
