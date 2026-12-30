import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from crono.session import (SessionError, load_marks, load_session, make_row, runs,
                           save_marks, write_csv, zero_report)

CONFIG = {
    "data": "2027-01-20", "temperatura": 10,
    "distanze_linee": {"A": 0, "B": 16.5, "C": 43.35},
    "distanze_fischio": {"A": 1.0, "B": 16.5, "C": 43.35},
    "telefoni": {"A": "s25", "B": "android", "C": "iphone"},
    "ordine": {"giro1": ["Rossi", "Bianchi"]},
}


class SessionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "giro1").mkdir()
        (self.dir / "calibrazione").mkdir()
        for name in ("giro1/A.MOV", "giro1/B.mp4", "giro1/C.mov", "calibrazione/s25-1.mp4", "calibrazione/s25-2.mp4"):
            (self.dir / name).touch()
        self.write(CONFIG)

    def write(self, config):
        (self.dir / "sessione.json").write_text(json.dumps(config), encoding="utf-8")

    def test_load(self):
        s = load_session(self.dir)
        self.assertEqual({k: p.name for k, p in s.videos["giro1"].items()}, {"A": "A.MOV", "B": "B.mp4", "C": "C.mov"})
        self.assertEqual([p.name for p in s.calibration["s25"]], ["s25-1.mp4", "s25-2.mp4"])
        self.assertEqual(s.calibration["iphone"], [])
        self.assertEqual(s.line_m["C"], 43.35)

    def test_bad_session_messages(self):
        cases = [
            ({**CONFIG, "temperatura": "dieci"}, "temperatura"),
            ({k: v for k, v in CONFIG.items() if k != "telefoni"}, "telefoni"),
            ({**CONFIG, "distanze_fischio": {"A": 1}}, "distanze_fischio"),
            ({**CONFIG, "ordine": {"giro2": ["Rossi"]}}, "giro2"),
            ({**CONFIG, "ordine": {"../fuori": ["Rossi"]}}, "fuori"),
            ({**CONFIG, "ordine": {}}, "ordine"),
        ]
        for config, word in cases:
            self.write(config)
            with self.assertRaisesRegex(SessionError, word):
                load_session(self.dir)
        (self.dir / "sessione.json").write_text("{", encoding="utf-8")
        with self.assertRaisesRegex(SessionError, "sessione.json"):
            load_session(self.dir)
        with self.assertRaisesRegex(SessionError, "nessuna"):
            load_session(self.dir / "nessuna")

    def test_whistle_count_mismatch_blocks_lap(self):
        with self.assertRaisesRegex(SessionError, "giro1: 3 fischi e 2 giocatori"):
            runs(load_session(self.dir), {}, "giro1", [5.0, 30.0, 60.0])

    def test_excluded_whistle_keeps_original_index(self):
        marks = {"fischi_esclusi": {"giro1": [1]}}
        self.assertEqual(runs(load_session(self.dir), marks, "giro1", [5.0, 30.0, 60.0]), [(0, "Rossi"), (2, "Bianchi")])

    def test_missing_line_leaves_blank(self):
        r = make_row("giro1", 1, "Rossi", {"A": 2.0, "C": 8.33})
        self.assertIsNone(r.first)
        self.assertIsNone(r.second)
        self.assertAlmostEqual(r.total, 6.33)
        self.assertIn("B", r.note)

    def test_impossible_time_is_refused(self):
        r = make_row("giro1", 1, "Rossi", {"A": 9.0, "B": 4.0, "C": 8.0})
        self.assertIsNone(r.first)
        self.assertIsNone(r.total)
        self.assertIn("ordine", r.note)

    def test_marks_survive_reopen(self):
        marks = {"passaggi": {"giro1/A/0": {"prima": {"i": 1, "x": 2, "y": 3}}}}
        self.assertEqual(load_marks(self.dir), {})
        save_marks(self.dir, marks)
        self.assertEqual(load_marks(self.dir), marks)

    def test_csv(self):
        out = self.dir / "risultati.csv"
        rows = [make_row("giro1", 1, "Rossi", {"A": 0.0, "B": 2.75, "C": 6.33}), make_row("giro1", 2, "=1+1", {"A": 0.0, "C": 6.0})]
        write_csv(rows, load_session(self.dir), out)
        raw = out.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        text = raw.decode("utf-8-sig")
        self.assertIn("0-16,5 m (s)", text.splitlines()[0])
        self.assertIn("giro1;1;Rossi;2,750;3,580;6,330;21,60;27,00;24,65;", text)
        self.assertIn("giro1;2;'=1+1;;;6,000;;;26,01;", text)

    def test_zero_report(self):
        self.assertTrue(zero_report([{"A": 1.0, "B": 1.005, "C": 0.996}] * 10)[0])
        self.assertFalse(zero_report([{"A": 1.0, "B": 1.030, "C": 1.0}] * 10)[0])
        ok, text = zero_report([{"A": 1.0, "B": 1.015}] * 10)
        self.assertFalse(ok)
        self.assertIn("prova 2", text)
        self.assertFalse(zero_report([])[0])

    def test_zero_report_compares_every_pair(self):
        ok, text = zero_report([{"A": 1.0, "B": 1.009, "C": 0.991}] * 10)  # B e C distano 18 ms
        self.assertFalse(ok)
        self.assertIn("C rispetto a B", text)

    def test_zero_report_needs_enough_passes(self):
        self.assertFalse(zero_report([{"A": 1.0, "B": 1.0, "C": 1.0}] * 4)[0])
        ok, text = zero_report([{"A": 1.0, "B": 1.0}] * 10, "ABC")
        self.assertFalse(ok)
        self.assertIn("C rispetto ad A, 0 passaggi", text)

    def test_zero_report_can_be_sent_to_the_page(self):
        ok, _ = zero_report([{"A": np.float64(1.0), "B": np.float64(1.001)}] * 10)
        self.assertEqual(json.dumps(ok), "true")


if __name__ == "__main__":
    unittest.main()
