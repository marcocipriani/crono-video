"""Cartella di una giornata: dati, clic salvati, risultati."""
import csv
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

LINES = "ABC"
VIDEO_TYPES = {".mov", ".mp4"}
MARKS = "marcature.json"
SAFE_NAME = re.compile(r"[\w-]+")
MAX_ZERO_DIFF, MAX_ZERO_MEAN, MIN_ZERO_PASSES = 0.02, 0.01, 5  # prova dello zero, secondi


class SessionError(Exception):
    pass


@dataclass(frozen=True)
class Session:
    folder: Path
    date: str
    temperature: float
    line_m: dict[str, float]
    whistle_m: dict[str, float]
    phones: dict[str, str]
    order: dict[str, list[str]]
    videos: dict[str, dict[str, Path]]
    calibration: dict[str, list[Path]]

    @property
    def is_zero(self) -> bool:
        """Prova dello zero: tutti i telefoni sulla stessa linea."""
        return len(set(self.line_m.values())) == 1


def _video(folder: Path, name: str) -> Path | None:
    if not folder.is_dir():
        return None
    return next((p for p in sorted(folder.iterdir()) if p.stem == name and p.suffix.lower() in VIDEO_TYPES), None)


def _numbers(config: dict, key: str) -> dict[str, float]:
    value = config[key]
    if not isinstance(value, dict) or not all(isinstance(v, (int, float)) and v >= 0 for v in value.values()):
        raise SessionError(f"sessione.json: «{key}» deve contenere distanze in metri")
    return {k: float(v) for k, v in value.items()}


def load_session(folder: Path) -> Session:
    folder = Path(folder)
    try:
        config = json.loads((folder / "sessione.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SessionError(f"{folder}: manca il file sessione.json") from None
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        raise SessionError(f"sessione.json non è scritto bene: {e}") from None
    needed = ("data", "temperatura", "distanze_linee", "distanze_fischio", "telefoni", "ordine")
    missing = [k for k in needed if k not in config]
    if missing:
        raise SessionError(f"sessione.json: manca {', '.join(missing)}")
    if not isinstance(config["temperatura"], (int, float)):
        raise SessionError("sessione.json: «temperatura» deve essere un numero in gradi")
    line_m, whistle_m = _numbers(config, "distanze_linee"), _numbers(config, "distanze_fischio")
    phones, order = config["telefoni"], config["ordine"]
    if not isinstance(order, dict) or not order or not all(isinstance(v, list) and v for v in order.values()):
        raise SessionError("sessione.json: «ordine» deve contenere almeno un giro con i giocatori")
    for name in [*order, *phones.values()]:
        if not SAFE_NAME.fullmatch(str(name)):
            raise SessionError(f"sessione.json: il nome «{name}» può avere solo lettere, numeri, - e _")

    videos = {}
    for lap in order:
        found = {line: _video(folder / lap, line) for line in LINES}
        videos[lap] = {line: path for line, path in found.items() if path}
        if len(videos[lap]) < 2:
            raise SessionError(f"{lap}: servono almeno 2 video tra A, B e C nella cartella {folder / lap}")
        for key, values in (("distanze_linee", line_m), ("distanze_fischio", whistle_m), ("telefoni", phones)):
            for line in videos[lap]:
                if line not in values:
                    raise SessionError(f"sessione.json: in «{key}» manca la linea {line}")
    calibration = {phone: [p for n in (1, 2) if (p := _video(folder / "calibrazione", f"{phone}-{n}"))]
                   for phone in phones.values()}
    return Session(folder, str(config["data"]), float(config["temperatura"]), line_m, whistle_m, phones,
                   {lap: [str(n) for n in names] for lap, names in order.items()}, videos, calibration)


def load_marks(folder: Path) -> dict:
    try:
        return json.loads((Path(folder) / MARKS).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        raise SessionError(f"{MARKS} è danneggiato: {e}") from None


def save_marks(folder: Path, marks: dict) -> None:
    path = Path(folder) / MARKS
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(marks, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def runs(session: Session, marks: dict, lap: str, whistles: list) -> list[tuple[int, str]]:
    """Abbina i fischi ai giocatori. Se i numeri non tornano si ferma, non indovina."""
    excluded = marks.get("fischi_esclusi", {}).get(lap, [])
    valid = [i for i in range(len(whistles)) if i not in excluded]
    names = session.order[lap]
    if len(valid) != len(names):
        raise SessionError(f"{lap}: {len(valid)} fischi{'o' if len(valid) == 1 else ''} e {len(names)} giocatori. "
                           "Togli i fischi in più oppure correggi l'ordine in sessione.json")
    return list(zip(valid, names))


@dataclass(frozen=True)
class Row:
    lap: str
    order: int
    athlete: str
    first: float | None
    second: float | None
    total: float | None
    note: str


def make_row(lap: str, order: int, athlete: str, common: dict[str, float], note: str = "") -> Row:
    notes = [note] if note else []
    missing = [line for line in LINES if line not in common]
    if missing:
        notes.append(f"manca {', '.join(missing)}")
    present = [common[line] for line in LINES if line in common]
    if any(b <= a for a, b in zip(present, present[1:])):
        return Row(lap, order, athlete, None, None, None, "; ".join([*notes, "passaggi in ordine sbagliato"]))

    def span(a, b):
        return common[b] - common[a] if a in common and b in common else None
    return Row(lap, order, athlete, span("A", "B"), span("B", "C"), span("A", "C"), "; ".join(notes))


def _it(value: float | None, digits: int) -> str:
    return "" if value is None else f"{value:.{digits}f}".replace(".", ",")


def write_csv(rows: list[Row], session: Session, out: Path) -> None:
    a, b, c = (session.line_m.get(line) for line in LINES)

    def label(x, y):
        return "?" if x is None or y is None else f"{x:g}-{y:g} m".replace(".", ",")

    def speed(x, y, t):
        return None if x is None or y is None or not t else abs(y - x) / t * 3.6
    parts = [(a, b), (b, c), (a, c)]
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["giro", "ordine", "atleta", *(f"{label(*p)} (s)" for p in parts),
                    *(f"media {label(*p)} (km/h)" for p in parts), "note"])
        for r in rows:
            times = (r.first, r.second, r.total)
            name = "'" + r.athlete if r.athlete.startswith(tuple("=+-@")) else r.athlete  # non diventa una formula
            w.writerow([r.lap, r.order, name, *(_it(t, 3) for t in times),
                        *(_it(speed(*p, t), 2) for p, t in zip(parts, times)), r.note])


def zero_report(passes: list[dict[str, float]], lines: str | None = None) -> tuple[bool, str]:
    """Prova dello zero: tutti i telefoni devono dare lo stesso istante."""
    lines = sorted(lines or {line for p in passes for line in p})
    texts, ok = [], len(lines) > 1
    for a, b in ((a, b) for i, a in enumerate(lines) for b in lines[i + 1:]):
        diffs = [float(p[b] - p[a]) for p in passes if a in p and b in p]
        text = f"{b} rispetto {'ad' if a == 'A' else 'a'} {a}, {len(diffs)} passaggi: "
        if diffs:
            mean, worst = sum(diffs) / len(diffs), max(map(abs, diffs))
            text += f"media {_it(mean * 1000, 1)} ms, massimo {_it(worst * 1000, 1)} ms. "
        if len(diffs) < MIN_ZERO_PASSES:
            good, verdict = False, f"Ne servono almeno {MIN_ZERO_PASSES}."
        elif good := worst <= MAX_ZERO_DIFF and abs(mean) <= MAX_ZERO_MEAN:
            verdict = "Va bene."
        elif max(diffs) - min(diffs) <= MAX_ZERO_DIFF:
            verdict = "Differenza costante: rifai la prova 2 (battiti di mani)."
        else:
            verdict = "Differenze sparse: controlla fischio, allineamento dei coni e luce."
        ok = ok and good
        texts.append(text + verdict)
    return ok, "\n".join(texts) or "Nessun passaggio completo da confrontare."
