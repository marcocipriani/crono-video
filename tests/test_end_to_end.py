import tempfile
import unittest
from pathlib import Path

import numpy as np

from crono import app
from crono.media import probe
from crono.session import load_session
from tests import session_fake as fake

TRUE_K = fake.K


class EndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name) / "ok"
        fake.build(cls.dir, claps=True)
        cls.session = load_session(cls.dir)
        cls.whistles = app.find_lap_whistles(cls.session, "giro1")

    def assertTimes(self, row):
        self.assertAlmostEqual(row.first, 2.750, delta=0.002)
        self.assertAlmostEqual(row.second, 3.580, delta=0.002)
        self.assertAlmostEqual(row.total, 6.330, delta=0.002)

    def test_times_match_truth(self):
        marks = fake.clicks(self.dir)
        rows = app.lap_rows(self.session, marks, "giro1", self.whistles, TRUE_K)
        self.assertEqual([r.athlete for r in rows], ["Rossi", "Bianchi"])
        for row in rows:
            self.assertTimes(row)
            self.assertEqual(row.note, "")

    def test_candidates_are_close(self):
        marks = fake.clicks(self.dir, lines="")
        for n in (0, 1):
            previous = None
            for line in "ABC":
                i = app.find_candidate(self.session, marks, "giro1", line, n, self.whistles, TRUE_K, previous)
                truth = fake.crossing(line, n)
                times = probe(self.session.videos["giro1"][line]).times
                self.assertLessEqual(abs(i - int(np.searchsorted(times, truth))), 3, (line, n))
                previous = fake.CROSS[line]

    def test_candidate_needs_the_line(self):
        self.assertIsNone(app.find_candidate(self.session, {}, "giro1", "A", 0, self.whistles, TRUE_K, None))

    def test_phone_offsets_from_claps(self):
        marks = {"contatti": {}}
        for phone in fake.K:
            times = probe(self.dir / "calibrazione" / f"{phone}-1.mov").times
            marks["contatti"][f"{phone}-1"] = {
                str(n): int(np.searchsorted(times, 1 + 1.0137 * n)) for n in range(10)}
        got = app.phone_offsets(self.session, marks)
        for phone, k in fake.K.items():
            self.assertAlmostEqual(got[phone], k, delta=0.004)
        self.assertEqual(app.phone_offsets(self.session, {}), {})

    def test_missing_calibration_is_noted(self):
        rows = app.lap_rows(self.session, fake.clicks(self.dir), "giro1", self.whistles, {"s25": 0.0})
        self.assertIn("senza calibrazione: android, iphone", rows[0].note)

    def test_line_redrawn_after_a_bump(self):
        marks = {"linee": {"giro1/A": [{"da_fischio": 0, "punti": [[1, 9], [1, 0]]}, {"da_fischio": 1, "punti": [[5, 9], [5, 0]]}]}}
        self.assertEqual(app.line_at(marks, "giro1", "A", 0), ((1, 9), (1, 0)))
        self.assertEqual(app.line_at(marks, "giro1", "A", 1), ((5, 9), (5, 0)))
        self.assertIsNone(app.line_at(marks, "giro1", "B", 0))

    def test_check_is_clean_but_warns(self):
        errors, warnings = app.check(self.session)
        self.assertEqual(errors, [])
        self.assertTrue(any("calibrazione" in w for w in warnings))
        self.assertFalse(any("fotogrammi" in w for w in warnings))  # 30 fps in B va bene

    def test_results_files(self):
        out = app.write_results(self.session, fake.clicks(self.dir))
        self.assertIn("giro1;1;Rossi;", out.read_text(encoding="utf-8-sig"))
        self.assertEqual(len(list((self.dir / "foto").glob("giro1-01-Rossi-*.jpg"))), 3)


if __name__ == "__main__":
    unittest.main()
