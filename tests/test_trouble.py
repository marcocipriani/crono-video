import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from crono import app
from crono.session import load_session, save_marks
from tests import session_fake as fake
from tests.fake import ffmpeg


class TroubleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        fake.build(cls.base / "full")
        cls.short_b = cls.base / "short.mov"  # B si ferma dopo il primo giocatore
        ffmpeg("-i", cls.base / "full/giro1/B.mov", "-t", "14", "-c", "copy", cls.short_b)

    def setUp(self):
        self.dir = self.base / self.id().rsplit(".", 1)[1]
        shutil.copytree(self.base / "full", self.dir)

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = app.main(list(args))
        return code, out.getvalue()

    def test_phone_stopped_early(self):
        shutil.copy(self.short_b, self.dir / "giro1/B.mov")
        session = load_session(self.dir)
        whistles = app.find_lap_whistles(session, "giro1")
        self.assertIsNone(whistles["B"][1])
        rows = app.lap_rows(session, fake.clicks(self.dir), "giro1", whistles, fake.K)
        self.assertAlmostEqual(rows[0].first, 2.750, delta=0.002)
        self.assertIsNone(rows[1].first)
        self.assertAlmostEqual(rows[1].total, 6.330, delta=0.002)

    def test_starting_phone_stopped_early(self):
        ffmpeg("-i", self.base / "full/giro1/A.mov", "-t", "12", "-c", "copy", self.dir / "a.mov")
        (self.dir / "a.mov").replace(self.dir / "giro1/A.mov")
        session = load_session(self.dir)
        whistles = app.find_lap_whistles(session, "giro1")
        self.assertIsNone(whistles["A"][1])
        rows = app.lap_rows(session, fake.clicks(self.dir), "giro1", whistles, fake.K)
        self.assertAlmostEqual(rows[0].total, 6.330, delta=0.002)
        self.assertIsNone(rows[1].total)
        self.assertAlmostEqual(rows[1].second, 3.580, delta=0.002)

    def test_time_of_another_player_is_never_used(self):
        marks = fake.clicks(self.dir)
        for line in "ABC":  # i passaggi del primo giocatore finiscono sul secondo, e viceversa
            p = marks["passaggi"]
            p[f"giro1/{line}/0"], p[f"giro1/{line}/1"] = p[f"giro1/{line}/1"], p[f"giro1/{line}/0"]
        session = load_session(self.dir)
        for row in app.lap_rows(session, marks, "giro1", app.find_lap_whistles(session, "giro1"), fake.K):
            self.assertEqual((row.first, row.second, row.total), (None, None, None))
            self.assertIn("fuori turno: A, B, C", row.note)

    def test_uncertain_calibration_is_noted(self):
        session = load_session(self.dir)
        rows = app.lap_rows(session, fake.clicks(self.dir), "giro1", app.find_lap_whistles(session, "giro1"), fake.K, {"android"})
        self.assertIn("calibrazione incerta: android", rows[0].note)
        self.assertEqual(app.uncertain({"android": [0.001, 0.046], "s25": [0.010, 0.012], "iphone": [0.0]}), {"android"})

    def test_slowed_video_is_an_error(self):
        shutil.copy(self.short_b, self.dir / "giro1/B.mov")
        b = self.dir / "giro1" / "B.mov"
        ffmpeg("-itsscale", "4", "-i", b, "-i", b, "-map", "0:v", "-map", "1:a", "-c", "copy", self.dir / "slow.mov")
        (self.dir / "slow.mov").replace(b)
        errors, _ = app.check(load_session(self.dir))
        self.assertIn("rallentato", errors[0])
        code, text = self.run_main("controlla", str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn("rallentato", text)

    def test_command_reports_missing_folder(self):
        code, text = self.run_main("controlla", "/nessuna")
        self.assertEqual(code, 1)
        self.assertIn("sessione.json", text)
        self.assertNotIn("Traceback", text)

    def test_zero_command(self):
        # stessi video, ma tre telefoni dichiarati sulla stessa linea: differenze di secondi
        config = (self.dir / "sessione.json").read_text().replace('"B": 16.5, "C": 43.35}, "distanze_fischio"', '"B": 0, "C": 0}, "distanze_fischio"')
        (self.dir / "sessione.json").write_text(config)
        save_marks(self.dir, fake.clicks(self.dir))
        code, text = self.run_main("zero", str(self.dir))
        self.assertEqual(code, 1)
        self.assertIn("B rispetto ad A, 2 passaggi", text)


if __name__ == "__main__":
    unittest.main()
