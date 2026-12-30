import json
import unittest

from tests import session_fake as fake
from tests.server_case import ServerCase


class ServerTest(ServerCase):
    def test_only_local(self):
        self.assertEqual(self.start().server_address[0], "127.0.0.1")
        self.assertEqual(self.get("/api/stato", Host="sito.example")[0], 403)
        self.assertEqual(self.post("/api/cerca", kind="text/plain")[0], 415)
        self.assertIn(b"<!doctype html>", self.get("/")[1].lower())

    def test_frames(self):
        self.start()
        code, body = self.get("/api/fotogramma?video=giro1/A&i=100")
        self.assertEqual((code, body[:2]), (200, b"\xff\xd8"))
        for bad in ("video=../../etc/passwd&i=1", "video=giro9/A&i=1", "video=giro1/A&i=999999", "video=giro1/A&i=-1",
                    "video=giro1/A&i=x", "i=1"):
            self.assertEqual(self.get(f"/api/fotogramma?{bad}")[0], 404, bad)

    def test_clicks_on_another_players_turn_are_refused(self):
        self.start()
        self.draw_lines()
        clicks = fake.clicks(self.dir)["passaggi"]
        for wrong, key in (("giro1/A/0", "giro1/A/1"), ("giro1/C/1", "giro1/C/0")):
            code, body = self.mark("passaggi", key, clicks[wrong])
            self.assertEqual(code, 400)
            self.assertIn("turno", body["errore"])

    def test_state_has_the_frame_of_every_whistle(self):
        self.start()
        frames = self.get("/api/stato")[1]["giri"][0]["fischi_i"]
        self.assertAlmostEqual(frames["A"][1], 17 * 60, delta=2)

    def test_bad_clicks_are_refused(self):
        self.start()
        a, b = {"i": 300, "x": 300, "y": 180}, {"i": 301, "x": 340, "y": 180}
        self.assertEqual(self.mark("passaggi", "giro1/A/0", {"prima": a, "dopo": b})[0], 400)  # linea non disegnata
        self.draw_lines()
        self.assertEqual(self.mark("passaggi", "giro1/A/0", {"prima": a, "dopo": b})[0], 200)
        code, body = self.mark("passaggi", "giro1/A/0", {"prima": a, "dopo": {**b, "x": 310}})
        self.assertEqual(code, 400)
        self.assertIn("lati opposti", body["errore"])
        for bad in ({"prima": a, "dopo": {**b, "i": 304}}, {"prima": b, "dopo": a}, {"prima": a}, "ciao",
                    {"prima": a, "dopo": {**b, "i": 10**9}}):
            self.assertEqual(self.mark("passaggi", "giro1/A/0", bad)[0], 400, bad)
        for section, key, value in (("passaggi", "giro9/A/0", {"mancante": True}), ("passaggi", "giro1/A/7", {"mancante": True}),
                                    ("altro", "x", 1), ("linee", "giro1/A", [{"da_fischio": 0, "punti": [[1, 5], [9, 5]]}]),
                                    ("contatti", "nessuno-1", {"0": 5}), ("fischi_esclusi", "giro1", [99])):
            self.assertEqual(self.mark(section, key, value)[0], 400, (section, key))
        self.assertEqual(self.get("/api/stato")[1]["passaggi"]["giro1/A/0"]["dopo"]["x"], 340)

    def test_mark_can_be_removed(self):
        self.start()
        self.assertEqual(self.mark("passaggi", "giro1/B/0", {"mancante": True})[0], 200)
        self.assertEqual(self.mark("passaggi", "giro1/B/0", None)[1]["passaggi"], {})

    def test_new_line_clears_old_candidates_and_bad_clicks(self):
        self.start()
        self.draw_lines()
        self.mark("passaggi", "giro1/A/0", {"prima": {"i": 300, "x": 300, "y": 180}, "dopo": {"i": 301, "x": 340, "y": 180}})
        code, state = self.mark("linee", "giro1/A", [{"da_fischio": 0, "punti": [[500, 350], [500, 10]]}])
        self.assertEqual(code, 200)
        self.assertNotIn("giro1/A/0", state["passaggi"])

    def test_results_blocked_on_mismatch(self):
        config = json.loads((self.dir / "sessione.json").read_text())
        config["ordine"]["giro1"] = ["Rossi", "Bianchi", "Verdi"]
        (self.dir / "sessione.json").write_text(json.dumps(config))
        self.start()
        self.assertIn("2 fischi e 3 giocatori", self.get("/api/stato")[1]["giri"][0]["errore"])
        code, body = self.post("/api/risultati")
        self.assertEqual(code, 409)
        self.assertIn("2 fischi e 3 giocatori", body["errore"])


if __name__ == "__main__":
    unittest.main()
