"""Prove della pagina: script vero, server vero, DOM finto. Serve Node."""
import os
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from crono.server import PAGE, make_server
from crono.session import load_session
from tests import session_fake as fake

NODE = shutil.which("node")
CASES = ("flusso", "fischio_proprio", "doppio_clic", "immagine_in_arrivo", "correzione", "dopo_un_urto", "risposta_vecchia",
         "ricerca_finita", "salto_lungo")


@unittest.skipUnless(NODE, "Node non installato")
class PageTest(unittest.TestCase):
    def test_script_is_valid(self):
        script = re.search(r"<script>(.*)</script>", PAGE.read_text(encoding="utf-8"), re.S)[1]
        r = subprocess.run([NODE, "--check", "-"], input=script, text=True, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_behaviour(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake.build(base / "full")

            def run(name):
                shutil.copytree(base / "full", base / name)
                server = make_server(load_session(base / name))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    return name, subprocess.run([NODE, Path(__file__).with_name("page_dom.js"),
                                                 f"http://127.0.0.1:{server.server_address[1]}", name],
                                                capture_output=True, text=True, timeout=50)
                finally:
                    server.shutdown()
                    server.server_close()
            with ThreadPoolExecutor(len(CASES)) as pool:
                for name, r in pool.map(run, os.environ.get("CASI", " ".join(CASES)).split()):
                    with self.subTest(name):
                        self.assertEqual(r.returncode, 0, r.stderr[-400:])


if __name__ == "__main__":
    unittest.main()
