import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot_check
import server


class PilotCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.dist = self.root / "dist"
        (self.dist / "assets").mkdir(parents=True)
        (self.dist / "assets/app.js").write_text("console.log('test')")
        (self.dist / "assets/app.css").write_text("body {}")
        self.page("production")
        for name, value in [("DIST", self.dist), ("DB", self.root / "garage.sqlite3")]:
            p = patch.object(server, name, value)
            p.start()
            self.addCleanup(p.stop)
        server.initialize()

        class Handler(server.Handler):
            private_origin = None
            allow_signup = True

        self.handler = Handler
        self.http = server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.http.server_port
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.shutdown)

    def shutdown(self):
        self.http.shutdown()
        self.thread.join()
        self.http.server_close()

    def page(self, mode):
        (self.dist / "index.html").write_text(
            f'<meta name="garagelog-build-mode" content="{mode}">'
            '<script type="module" src="/assets/app.js"></script>'
            '<link rel="stylesheet" href="/assets/app.css">'
        )

    def test_ready_local(self):
        self.assertTrue(pilot_check.check(self.port))

    def test_ready_private_requires_correct_host_and_closed_signup(self):
        self.handler.private_origin = "https://garage.example.test"
        self.handler.allow_signup = False
        self.assertFalse(pilot_check.check(self.port, self.handler.private_origin))
        with self.assertRaisesRegex(ValueError, "HTTP 403"):
            pilot_check.check(self.port)
        self.handler.allow_signup = True
        with self.assertRaisesRegex(ValueError, "open registrations"):
            pilot_check.check(self.port, self.handler.private_origin)

    def test_rejects_preview_and_missing_asset(self):
        self.page("preview")
        with self.assertRaisesRegex(ValueError, "account build"):
            pilot_check.check(self.port)
        self.page("production")
        (self.dist / "assets/app.js").unlink()
        with self.assertRaisesRegex(ValueError, "HTTP 404"):
            pilot_check.check(self.port)

    def test_rejects_unavailable_database(self):
        server.DB = self.root / "missing.sqlite3"
        with self.assertRaisesRegex(ValueError, "HTTP 503"):
            pilot_check.check(self.port)


if __name__ == "__main__":
    unittest.main()
