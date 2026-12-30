import json
import unittest
from pathlib import Path

from tests import session_fake as fake
from tests.fake import make_video
from tests.server_case import ServerCase


class ReopenTest(ServerCase):
    def test_full_flow_survives_reopen(self):
        self.start()
        clicks = fake.clicks(self.dir)
        self.draw_lines()
        self.assertEqual(self.post("/api/cerca")[0], 200)
        state = self.wait_search()
        self.assertEqual(state["avanzamento"], {"attivo": False, "fatti": 6, "totale": 6})
        for key, click in clicks["passaggi"].items():
            self.assertTrue(state["candidati"][key]["trovato"], key)
            self.assertLessEqual(abs(state["candidati"][key]["i"] - click["dopo"]["i"]), 3, key)
        for key, click in list(clicks["passaggi"].items())[:5]:
            self.assertEqual(self.mark("passaggi", key, click)[0], 200)

        self.start()  # programma riaperto
        state = self.get("/api/stato")[1]
        self.assertEqual(len(state["passaggi"]), 5)
        self.assertEqual(len(state["candidati"]), 6)
        self.assertIsNone(state["giri"][0]["righe"][1]["totale"])
        key, click = list(clicks["passaggi"].items())[5]
        state = self.mark("passaggi", key, click)[1]
        self.assertAlmostEqual(state["giri"][0]["righe"][1]["primo"], 2.750 - 0.035, delta=0.002)  # B non calibrato
        code, body = self.post("/api/risultati")
        self.assertEqual(code, 200)
        self.assertTrue(Path(body["percorso"]).exists())

    def test_zero_session(self):
        config = json.loads((self.dir / "sessione.json").read_text())
        config["distanze_linee"] = {"A": 0, "B": 0, "C": 0}
        (self.dir / "sessione.json").write_text(json.dumps(config))
        self.start()
        self.draw_lines()
        for key, click in fake.clicks(self.dir)["passaggi"].items():
            self.assertEqual(self.mark("passaggi", key, click)[0], 200, key)
        self.start()
        state = self.get("/api/stato")[1]
        self.assertIs(state["esito_zero"]["ok"], False)
        self.assertIn("2 passaggi", state["esito_zero"]["testo"])

    def test_replaced_video_drops_its_clicks_and_images(self):
        self.start()
        self.draw_lines()
        for key, click in fake.clicks(self.dir)["passaggi"].items():
            self.mark("passaggi", key, click)
        self.wait_search()
        before = self.get("/api/fotogramma?video=giro1/A&i=300")[1]
        make_video(self.dir / "giro1" / "A.mov", 30, 31, [fake.crossing("A", n) for n in (0, 1)], [3.0, 17.0])
        self.start()
        state = self.get("/api/stato")[1]
        self.assertIn("giro1/A", state["avvisi"][0])
        self.assertEqual(state["passaggi"], {})
        self.assertEqual(sorted(state["linee"]), ["giro1/B", "giro1/C"])
        self.assertEqual(len(list(self.dir.glob("marcature-*.json"))), 1)
        self.assertNotEqual(self.get("/api/fotogramma?video=giro1/A&i=300")[1], before)
        self.start()
        self.assertEqual(self.get("/api/stato")[1]["avvisi"], [])


if __name__ == "__main__":
    unittest.main()
