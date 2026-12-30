"""Una giornata finta completa: 3 telefoni con orologi, ritardi e fotogrammi diversi."""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from crono.media import probe
from crono.timing import speed_of_sound
from tests.fake import make_video, runner_x

PHONES = {"A": "s25", "B": "android", "C": "iphone"}
FPS = {"A": 60, "B": 30, "C": 120}
CLOCK = {"A": 0.0, "B": 3.217, "C": -1.4}
K = {"s25": 0.0, "android": 0.035, "iphone": -0.012}
WHISTLE_M = {"A": 1.0, "B": 16.5, "C": 43.35}
CROSS = {"A": 2.00, "B": 4.75, "C": 8.33}  # secondi dal fischio
EMITTED = [3.0, 17.0]
LINE = [[320, 350], [320, 10]]


def crossing(line, n):
    return EMITTED[n] + CROSS[line] + CLOCK[line]


def build(folder: Path, claps=False):
    (folder / "giro1").mkdir(parents=True)
    (folder / "calibrazione").mkdir()
    (folder / "sessione.json").write_text(json.dumps({
        "data": "2027-01-20", "temperatura": 10, "distanze_linee": {"A": 0, "B": 16.5, "C": 43.35},
        "distanze_fischio": WHISTLE_M, "telefoni": PHONES, "ordine": {"giro1": ["Rossi", "Bianchi"]}}))

    def video(line):
        heard = [e + CLOCK[line] + WHISTLE_M[line] / speed_of_sound(10) for e in EMITTED]
        make_video(folder / "giro1" / f"{line}.mov", FPS[line], 31, [crossing(line, n) for n in (0, 1)],
                   heard, k=K[PHONES[line]], seed=ord(line))

    def clap(line):
        phone = PHONES[line]
        make_video(folder / "calibrazione" / f"{phone}-1.mov", FPS[line], 12, k=K[phone],
                   claps=[1 + 1.0137 * i for i in range(10)])
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(video, "ABC"))
        if claps:
            list(pool.map(clap, "ABC"))


def clicks(folder: Path, lines="ABC", players=(0, 1)) -> dict:
    """I clic che farebbe una persona precisa."""
    marks = {"linee": {f"giro1/{line}": [{"da_fischio": 0, "punti": LINE}] for line in "ABC"}, "passaggi": {}}
    for line in lines:
        times = probe(folder / "giro1" / f"{line}.mov").times
        for n in players:
            tc = crossing(line, n)
            i = int(np.searchsorted(times, tc))
            if i < len(times):
                marks["passaggi"][f"giro1/{line}/{n}"] = {
                    key: {"i": j, "x": runner_x(times[j], tc), "y": 180} for key, j in (("prima", i - 1), ("dopo", i))}
    return marks
