from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from bondledger.server import Desk


class QuietDesk(Desk):
    def log_message(self, *args):
        pass


class EntryPoints(unittest.TestCase):
    def test_http_roundtrip_and_failed_edit(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), QuietDesk) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"

            def post(path, data):
                request = Request(base + path, json.dumps(data).encode(), method="POST")
                with urlopen(request, timeout=3) as res:
                    return json.load(res)

            try:
                with urlopen(base + "/api/examples", timeout=3) as res:
                    cases = json.load(res)
                for q in cases:
                    r = post("/api/price", q)
                    self.assertEqual(post("/api/verify", r)["verified"], r["sha256"])
                cases[0]["bond"]["face"] = "nan"
                with self.assertRaises(HTTPError) as err:
                    post("/api/price", cases[0])
                self.assertEqual(err.exception.code, 422)
            finally:
                server.shutdown()
                thread.join()

    def test_stream_continues_after_bad_row(self):
        sample = Path("examples/book.jsonl").read_text().splitlines()[0]
        proc = subprocess.run(
            [sys.executable, "-m", "bondledger", "book", "examples/market.json", "-"],
            input=sample + "\n{}\n" + sample + "\n",
            text=True,
            capture_output=True,
        )
        rows = list(map(json.loads, proc.stdout.splitlines()))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual([r["line"] for r in rows], [1, 2, 3])
        self.assertEqual(rows[0]["clean"], rows[2]["clean"])
        self.assertIn("error", rows[1])
