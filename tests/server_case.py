import json
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from crono.server import make_server
from crono.session import load_session
from tests import session_fake as fake


class ServerCase(unittest.TestCase):
    """Una copia della giornata finta e un server vero per ogni prova."""
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.base = Path(tmp.name)
        fake.build(cls.base / "full")

    def setUp(self):
        self.dir = self.base / self.id().rsplit(".", 1)[1]
        shutil.copytree(self.base / "full", self.dir)

    def start(self):
        server = make_server(load_session(self.dir))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"
        return server

    def get(self, path, **headers):
        return self.send(urllib.request.Request(self.url + path, headers=headers))

    def post(self, path, body=None, kind="application/json"):
        return self.send(urllib.request.Request(self.url + path, json.dumps(body or {}).encode(), {"Content-Type": kind}))

    def send(self, request):
        try:
            with urllib.request.urlopen(request) as r:
                code, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                code, raw = e.code, e.read()
        return code, (json.loads(raw) if raw[:1] in b"{[" else raw)

    def mark(self, section, key, value):
        return self.post("/api/marcature", {"sezione": section, "chiave": key, "valore": value})

    def draw_lines(self):
        for line in "ABC":
            code, _ = self.mark("linee", f"giro1/{line}", [{"da_fischio": 0, "punti": fake.LINE}])
            self.assertEqual(code, 200)

    def wait_search(self):
        for _ in range(300):
            state = self.get("/api/stato")[1]
            if not state["avanzamento"]["attivo"]:
                return state
            time.sleep(0.1)
        self.fail("ricerca mai finita")
