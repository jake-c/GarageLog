import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener
from urllib.error import HTTPError
from unittest.mock import patch
import server


class GarageFlow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        server.DB = Path(self.tmp.name) / "test.sqlite3"
        server.initialize()
        self.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()
        self.first = build_opener(HTTPCookieProcessor(CookieJar()))
        self.second = build_opener(HTTPCookieProcessor(CookieJar()))

    def tearDown(self):
        self.http.shutdown()
        self.thread.join()
        self.http.server_close()
        self.tmp.cleanup()

    def call(self, client, path, data=None, method=None, extra=None):
        req = Request(self.url + "/api" + path, data=json.dumps(data).encode() if data is not None else None,
                      headers={"Content-Type":"application/json", **(extra or {})}, method=method)
        try:
            response = client.open(req, timeout=4)
        except HTTPError as exc:
            response = exc
        with response:
            return response.code, json.load(response)

    def test_web_manifest_content_type_and_host_validation(self):
        public = Path(server.__file__).resolve().parent / "public"
        with patch.object(server, "DIST", public):
            with self.first.open(self.url + "/manifest.webmanifest", timeout=4) as response:
                self.assertEqual(response.headers.get_content_type(), "application/manifest+json")
                self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(json.load(response)["display"], "standalone")
            with self.assertRaises(HTTPError) as error:
                self.first.open(Request(self.url + "/manifest.webmanifest",
                                        headers={"Host": "untrusted.example"}), timeout=4)
            self.assertEqual(error.exception.code, 403)

    def test_sqlite_connections_close_after_success_and_api_error(self):
        opened, closed = [], []
        real_connect = sqlite3.connect

        class TrackedConnection(sqlite3.Connection):
            def close(self):
                closed.append((id(self), self.in_transaction))
                super().close()

        def tracking_connect(*args, **kwargs):
            conn = real_connect(*args, **kwargs, factory=TrackedConnection)
            opened.append(conn)
            return conn

        user = {"email": "closure@example.test", "password": "synthetic-password"}
        with patch.object(server.sqlite3, "connect", side_effect=tracking_connect):
            server.initialize()
            self.assertEqual(self.call(self.first, "/register", user)[0], 200)
            self.assertEqual(self.call(self.second, "/register", user)[0], 409)
            self.assertEqual(self.call(self.first, "/vehicles", {
                "year": 2001, "make": "Example", "model": "Car", "mileage": 123
            })[0], 201)
            self.assertEqual(self.call(self.first, "/garage")[1][0]["mileage"], 123)
            self.assertEqual(self.call(self.second, "/garage")[0], 401)
        # Retain references to the connections so GC cannot conceal a leak.
        self.assertEqual(len(opened), 6)
        self.assertEqual(closed, [(id(conn), False) for conn in opened])
        self.assertEqual(self.call(self.second, "/login", user)[0], 200)
        self.assertEqual(self.call(self.second, "/garage")[1][0]["mileage"], 123)

    def test_sqlite_connection_is_closed_if_setup_fails(self):
        tracked = []
        class SetupFailure(sqlite3.Connection):
            def execute(self, sql, *args):
                raise sqlite3.OperationalError("synthetic setup failure")

            def close(self):
                tracked.append(True)
                super().close()

        conn = sqlite3.connect(server.DB, factory=SetupFailure)
        with patch.object(server.sqlite3, "connect", return_value=conn):
            with self.assertRaises(sqlite3.OperationalError):
                server.connect()
        self.assertEqual(tracked, [True])
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.cursor()

    def test_request_logs_are_structured_and_do_not_include_private_values(self):
        email = "private-test@example.test"
        password = "private test password"
        query = "secret-query-string"
        with self.assertLogs("garagelog.http", level="INFO") as captured:
            self.assertEqual(self.call(self.first, "/register", {"email": email, "password": password})[0], 200)
            _, vehicle = self.call(self.first, "/vehicles", {"year": 2002, "make": "Example", "model": "Car",
                                                               "mileage": 20, "nickname": "private-vehicle-nickname"})
            base = "/vehicles/" + vehicle["id"] + "/problems"
            _, problem = self.call(self.first, base, {"title": "private-problem-title", "date": "2026-12-01"})
            path = base + "/" + problem["id"]
            self.assertEqual(self.call(self.first, path, {"title": "private-edited-title"}, "PATCH")[0], 200)
            self.assertEqual(self.call(self.first, path + "?q=" + query, {"title": ""}, "PATCH")[0], 400)
            self.assertEqual(self.call(self.second, "/garage", extra={"Cookie": "private-cookie-value"})[0], 401)
            self.assertEqual(self.call(self.first, "/not-a-route/" + email)[0], 404)
            with patch.object(server, "DB", Path(self.tmp.name) / "missing.sqlite3"):
                self.assertEqual(self.call(self.first, "/health")[0], 503)
            # Verify that the HTTP handler's own errors also redact raw inputs.
            conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=4)
            try:
                conn.request("PRIVATE-METHOD", "/secret-path?" + query)
                response = conn.getresponse()
                self.assertEqual(response.status, 501)
                response.read()
            finally:
                conn.close()
        records = [json.loads(r.getMessage()) for r in captured.records]
        self.assertEqual(len(records), 9)
        self.assertEqual([r["status"] for r in records], [200, 201, 201, 200, 400, 401, 404, 503, 501])
        self.assertEqual(records[3]["route"], "/api/vehicles/{vehicleId}/problems/{recordId}")
        self.assertEqual(records[4]["route"], records[3]["route"])
        self.assertEqual(records[4]["level"], "WARNING")
        self.assertEqual(records[7]["level"], "ERROR")
        self.assertEqual(records[6]["route"], "unknown_api")
        self.assertEqual(records[-1]["method"], "OTHER")
        self.assertTrue(all(r["duration_ms"] >= 0 and r["timestamp"].endswith("+00:00") for r in records))
        logs = "\n".join(captured.output)
        for private in (email, password, query, vehicle["id"], problem["id"], "private-vehicle-nickname",
                        "private-problem-title", "private-edited-title", "private-cookie-value",
                        "PRIVATE-METHOD", "secret-path", "127.0.0.1"):
            self.assertNotIn(private, logs)

    def test_health_checks_sqlite_without_signin_or_creating_missing_db(self):
        self.assertEqual(self.call(self.first, "/health"), (200, {"ok": True}))
        self.assertEqual(self.call(self.first, "/health", {}), (405, {"error": "Use GET."}))
        self.assertEqual(self.call(self.first, "/health", extra={"Host": "unconfigured.example.test"})[0], 403)
        missing = Path(self.tmp.name) / "missing # db.sqlite3"
        with patch.object(server, "DB", missing):
            self.assertEqual(self.call(self.first, "/health"), (503, {"ok": False}))
            self.assertFalse(missing.exists())
            missing.touch()
            self.assertEqual(self.call(self.first, "/health"), (503, {"ok": False}))
            self.assertEqual(missing.stat().st_size, 0)


    def test_import_export_preserves_records_and_refuses_overwrite(self):
        self.assertEqual(self.call(self.first, "/garage/import", {"format": 1, "vehicles": []})[0], 401)
        for client, email in ((self.first, "one@example.test"), (self.second, "two@example.test")):
            self.assertEqual(self.call(client, "/register", {"email": email, "password": "a sample password"})[0], 200)
        _, existing = self.call(self.second, "/vehicles", {"year": 2002, "make": "Example", "model": "Car", "mileage": 20})
        open_problem = {"id": "p", "title": "Intermittent noise", "date": "2026-12-01",
                        "notes": "Noise on bumps", "hypotheses": "Inspect bushings", "status": "open", "resolution": ""}
        closed_problem = {**open_problem, "id": "q", "title": "Old noise", "status": "resolved", "resolution": "Replaced link"}
        service = {"id": "m", "title": "Oil", "date": "2026-12-02", "notes": "", "mileage": 200,
                   "nextMileage": 500, "nextDate": "", "costCents": 100}
        source = {"id": existing["id"], "year": 2000, "make": "Example", "model": "Truck", "mileage": 300, "nickname": "",
                  "maintenance": [service], "problems": [open_problem, closed_problem]}
        payload = {"format": 1, "exportedAt": "2026-12-22T00:00:00Z", "vehicles": [source]}
        invalid = {**payload, "vehicles": [source, {**source, "problems": [{**open_problem, "status": "typo"}]}]}
        self.assertEqual(self.call(self.first, "/garage/import", invalid)[0], 400)
        self.assertEqual(self.call(self.first, "/garage"), (200, []))
        self.assertEqual(self.call(self.first, "/garage/import", payload, extra={"Origin": "https://other.example"})[0], 403)
        self.assertEqual(self.call(self.second, "/garage/import", payload)[0], 409)
        self.assertEqual(self.call(self.first, "/garage/import", payload), (201, {"vehicles": 1, "records": 3}))
        code, rows = self.call(self.first, "/garage")
        self.assertEqual(code, 200)
        self.assertEqual(len(rows), 1)
        imported = rows[0]
        self.assertNotEqual(imported["id"], source["id"])
        for key in ("year", "make", "model", "mileage", "nickname"):
            self.assertEqual(imported[key], source[key])
        for kind in ("maintenance", "problems"):
            for original, saved in zip(source[kind], imported[kind], strict=True):
                self.assertNotEqual(original["id"], saved["id"])
                self.assertEqual({k:v for k,v in saved.items() if k != "id"},
                                 {k:v for k,v in original.items() if k != "id"})
        self.assertEqual(self.call(self.first, "/garage/import", payload)[0], 409)
        self.assertEqual(self.call(self.first, "/garage"), (200, rows))
        self.assertEqual([vehicle["id"] for vehicle in self.call(self.second, "/garage")[1]], [existing["id"]])

    def test_edit_vehicle_metadata_keeps_history_and_mileage(self):
        for client, email in ((self.first, "owner@example.test"), (self.second, "other@example.test")):
            self.assertEqual(self.call(client, "/register", {"email":email,"password":"synthetic password"})[0],200)
        _, created = self.call(self.first, "/vehicles", {"year":2002,"make":"Example","model":"Car","mileage":100,"nickname":"Old"})
        path = "/vehicles/" + created["id"]
        self.assertEqual(self.call(self.first, path + "/maintenance", {"title":"Oil","date":"2026-12-01","mileage":120})[0],201)
        self.assertEqual(self.call(self.first, path + "/problems", {"title":"Noise","date":"2026-12-02","notes":"Over bumps"})[0],201)
        before = self.call(self.first, "/garage")[1][0]
        edit = {"year":2003,"make":" Example ","model":"New model","nickname":""}
        self.assertEqual(self.call(self.second, path, edit, "PATCH")[0],404)
        for invalid in ({**edit,"model":""}, {**edit,"year":1800}, {**edit,"mileage":0}, {"nickname":"partial"}, {**edit,"nickname":"x"*71}):
            self.assertEqual(self.call(self.first, path, invalid, "PATCH")[0],400)
        self.assertEqual(self.call(self.first, "/garage")[1][0],before)
        self.assertEqual(self.call(self.first, path, edit, "PATCH")[0],200)
        self.assertEqual(self.call(self.first, "/garage")[1][0],{**before,**edit,"make":"Example"})
        self.assertEqual(self.call(self.first, path, {"mileage":150}, "PATCH")[0],200)
        self.assertEqual(self.call(self.first, path, {"mileage":149}, "PATCH")[0],400)
        self.assertEqual(self.call(self.first, "/garage")[1][0]["mileage"],150)

    def test_edit_open_problem(self):
        owner, other = self.first, self.second
        self.assertEqual(self.call(owner, "/register", {"email":"owner@example.test","password":"long test password"})[0],200)
        self.assertEqual(self.call(other, "/register", {"email":"other@example.test","password":"another test password"})[0],200)
        _, vehicle = self.call(owner, "/vehicles", {"year":2004,"make":"Toyota","model":"4Runner","mileage":180000})
        base = "/vehicles/" + vehicle["id"] + "/problems"
        problem = {"title":"Noise","date":"2026-12-05","notes":"Over bumps","hypotheses":"Inspect bushings"}
        code, created = self.call(owner, base, problem)
        self.assertEqual(code,201)
        path = base + "/" + created["id"]
        edit = {"title":"Rear clunk","hypotheses":"Inspect bushings\nCheck sway bar links"}
        self.assertEqual(self.call(other, path, edit, "PATCH")[0],404)
        self.assertEqual(self.call(owner, path, {"title":"    "}, "PATCH")[0],400)
        self.assertEqual(self.call(owner, path, {"hypotheses":"x" * 2001}, "PATCH")[0],400)
        self.assertEqual(self.call(owner, path, {**edit,"status":"resolved"}, "PATCH")[0],400)
        self.assertEqual(self.call(owner, path, edit, "PATCH")[0],200)
        _, data = self.call(owner, "/garage")
        record = data[0]["problems"][0]
        self.assertEqual(record, {**problem, **edit, "id":created["id"],"status":"open","resolution":""})
        self.assertEqual(self.call(owner, path, {"notes":"  Happens only when cold.  "}, "PATCH")[0],200)
        self.assertEqual(self.call(other, path, {"notes":"Unauthorized"}, "PATCH")[0],404)
        self.assertEqual(self.call(owner, path, {"notes":"x" * 2001}, "PATCH")[0],400)
        self.assertEqual(self.call(owner, path, {"title":"Discard this","notes":123}, "PATCH")[0],400)
        _, data = self.call(owner, "/garage")
        record = {**record, "notes":"Happens only when cold."}
        self.assertEqual(data[0]["problems"][0], record)
        self.assertEqual(self.call(owner, path, {"notes":""}, "PATCH")[0],200)
        _, data = self.call(owner, "/garage")
        record = {**record, "notes":""}
        self.assertEqual(data[0]["problems"][0], record)
        self.assertEqual(self.call(owner, path, {"status":"resolved","resolution":"Replaced a worn link"}, "PATCH")[0],200)
        self.assertEqual(self.call(owner, path, {"notes":"Changed after work"}, "PATCH")[0],409)
        self.assertEqual(self.call(owner, path, {"title":"Changed after work"}, "PATCH")[0],409)
        _, data = self.call(owner, "/garage")
        self.assertEqual(data[0]["problems"][0], {**record,"status":"resolved","resolution":"Replaced a worn link"})

    def test_closed_signup_keeps_existing_accounts_working(self):
        creds = {"email": "owner@example.test", "password": "a long test password"}
        self.assertEqual(self.call(self.first, "/session")[1]["allowSignup"], True)
        self.assertEqual(self.call(self.first, "/register", creds)[0], 200)
        with patch.object(server.Handler, "allow_signup", False):
            self.assertEqual(self.call(self.second, "/session"), (200, {"user": None, "allowSignup": False}))
            self.assertEqual(self.call(self.second, "/register", {**creds, "email": "new@example.test"}),
                             (403, {"error": "New GarageLog accounts are closed."}))
            self.assertEqual(self.call(self.first, "/garage"), (200, []))
            self.assertEqual(self.call(self.second, "/login", creds)[0], 200)
            self.assertEqual(self.call(self.second, "/garage"), (200, []))
        self.assertEqual(self.call(self.second, "/register", {**creds, "email": "new@example.test"})[0], 200)

    def test_full_account_flow(self):
        first, second = self.first, self.second
        credentials = {"email":"owner@example.test","password":"a very long sample password"}
        self.assertEqual(self.call(first, "/garage")[0], 401)
        self.assertEqual(self.call(first, "/register", credentials, extra={"Origin":"https://other.example"})[0],403)
        self.assertEqual(self.call(first, "/register", credentials)[0], 200)
        v = {"year":2004,"make":"Toyota","model":"4Runner","mileage":180000,"nickname":"Test Truck"}
        code, result = self.call(first, "/vehicles", v)
        self.assertEqual(code, 201)
        path = "/vehicles/" + result["id"]
        entry = {"title":"Oil & filter","date":"2026-12-05","mileage":180200,"nextMileage":184200,
                 "nextDate":"2027-03-01","costCents":6550,"notes":"Test record"}
        self.assertEqual(self.call(first,path+"/maintenance", {**entry, "nextMileage":1})[0],400)
        self.assertEqual(self.call(first,path+"/maintenance",entry)[0],201)
        problem = {"title":"Intermittent noise","date":"2026-12-05","notes":"Over bumps","hypotheses":"Inspect bushings"}
        code, result = self.call(first,path+"/problems",problem)
        self.assertEqual(code,201)
        problem_path = path+"/problems/"+result["id"]
        self.assertEqual(self.call(first,problem_path,{"status":"resolved","resolution":"Test note"},"PATCH")[0],200)
        self.assertEqual(self.call(first,path,{"mileage":182000},"PATCH")[0],200)
        self.assertEqual(self.call(first,"/logout",{})[0],200)
        self.assertEqual(self.call(first,"/garage")[0],401)
        self.assertEqual(self.call(first,"/login",{**credentials,"password":"an incorrect password"})[0],401)
        self.assertEqual(self.call(first,"/login",credentials)[0],200)
        self.assertEqual(self.call(second,"/register",{"email":"other@example.test","password":"another long test password"})[0],200)
        self.assertEqual(self.call(second,"/garage"),(200,[]))
        self.assertEqual(self.call(second,path+"/maintenance",entry)[0],404)
        self.assertEqual(self.call(second,problem_path,{"status":"open"},"PATCH")[0],404)
        self.assertEqual(self.call(second,path,{"mileage":190000},"PATCH")[0],404)
        code, garage = self.call(first,"/garage")
        self.assertEqual(code,200)
        self.assertEqual(garage[0]["mileage"],182000)
        self.assertEqual(garage[0]["maintenance"][0]["costCents"],6550)
        self.assertEqual(garage[0]["problems"][0]["status"],"resolved")
        self.assertEqual(garage[0]["problems"][0]["hypotheses"],"Inspect bushings")


class PrivateProxyFlow(unittest.TestCase):
    origin = "https://garage.example.test"
    host = "garage.example.test"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        old_db = server.DB
        server.DB = Path(self.tmp.name) / "test.sqlite3"
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, server, "DB", old_db)
        server.initialize()
        self.start_listener()
        self.addCleanup(self.stop_listener)

    def test_health_uses_configured_proxy_host_without_creating_a_session(self):
        self.assertEqual(self.call("GET", "/health"), (200, {"ok": True}, None))
        self.assertEqual(self.call("GET", "/health", host="localhost")[0], 403)

    def start_listener(self):
        class ProxyHandler(server.Handler):
            private_origin = PrivateProxyFlow.origin

        self.http = server.ThreadingHTTPServer(("127.0.0.1", 0), ProxyHandler)
        self.thread = threading.Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def stop_listener(self):
        self.http.shutdown()
        self.thread.join()
        self.http.server_close()

    def call(self, method, path, data=None, *, host=None, origin=None, extra=None):
        conn = HTTPConnection("127.0.0.1", self.http.server_port, timeout=4)
        headers = {"Host": self.host if host is None else host}
        if origin is not None:
            headers["Origin"] = origin
        headers.update(extra or {})
        body = json.dumps(data) if data is not None else None
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            conn.request(method, "/api" + path, body, headers)
            reply = conn.getresponse()
            return reply.status, json.loads(reply.read()), reply.getheader("Set-Cookie")
        finally:
            conn.close()

    def test_configuration_only_accepts_a_single_canonical_origin(self):
        self.assertIsNone(server.private_origin(None))
        self.assertEqual(server.private_origin(self.origin), self.origin)
        for value in ("http://garage.example.test", self.origin + "/", self.origin + ":443",
                      self.origin + "?mode=1", self.origin + "#demo", "https://localhost",
                      "https://127.0.0.1", "https://garage.example.test@other.test",
                      "https://*.example.test", self.origin.upper(), " " + self.origin):
            with self.subTest(value=value), self.assertRaises(ValueError):
                server.private_origin(value)

    def test_closed_staging_keeps_two_garages_separate_after_restart(self):
        def sign_in(path, label):
            creds = {"email": f"{label}@example.test", "password": f"{label} test password"}
            status, _, session = self.call("POST", path, creds, origin=self.origin)
            self.assertEqual(status, 200)
            return {"Cookie": session.split(";", 1)[0]}

        def add_vehicle(label, service):
            auth = sign_in("/register", label)
            vehicle = {"year": 2008, "make": "Example", "model": "Wagon",
                       "mileage": 50000, "nickname": label}
            status, saved, _ = self.call("POST", "/vehicles", vehicle,
                                         origin=self.origin, extra=auth)
            self.assertEqual(status, 201)
            log = {"title": service, "date": "2026-12-14", "mileage": 50000}
            status, _, _ = self.call("POST", f"/vehicles/{saved['id']}/maintenance",
                                     log, origin=self.origin, extra=auth)
            self.assertEqual(status, 201)

        garages = {"north": "Oil change", "south": "Brake inspection"}
        for label, service in garages.items():
            add_vehicle(label, service)

        self.stop_listener()
        self.start_listener()
        with patch.object(self.http.RequestHandlerClass, "allow_signup", False):
            self.assertEqual(self.call("POST", "/register",
                                       {"email": "new@example.test", "password": "a test password"},
                                       origin=self.origin)[0], 403)
            for label, service in garages.items():
                with self.subTest(label=label):
                    auth = sign_in("/login", label)
                    status, vehicles, _ = self.call("GET", "/garage", extra=auth)
                    self.assertEqual(status, 200)
                    self.assertEqual([vehicle["nickname"] for vehicle in vehicles], [label])
                    self.assertEqual([log["title"] for log in vehicles[0]["maintenance"]], [service])

    def test_host_origin_and_persistent_account(self):
        creds = {"email": "owner@example.test", "password": "long example password"}
        self.assertEqual(self.call("GET", "/session", host="127.0.0.1",
                                   extra={"X-Forwarded-Host": self.host})[0], 403)
        self.assertEqual(self.call("GET", "/session", host="other.example.test")[0], 403)
        self.assertEqual(self.call("GET", "/session")[0], 200)
        for origin in (None, "null", "http://" + self.host, "https://other.example.test"):
            with self.subTest(origin=origin):
                self.assertEqual(self.call("POST", "/register", creds, origin=origin)[0], 403)
        self.assertEqual(self.call("POST", "/register", creds, origin=self.origin,
                                   extra={"Sec-Fetch-Site": "cross-site"})[0], 403)
        status, _, cookie = self.call("POST", "/register", creds, origin=self.origin)
        self.assertEqual(status, 200)
        self.assertTrue(cookie.startswith("__Host-garage_session="))
        for attribute in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(attribute, cookie.split("; "))
        auth = {"Cookie": cookie.split(";", 1)[0]}
        v = {"year": 2000, "make": "Example", "model": "Truck", "mileage": 90000}
        self.assertEqual(self.call("POST", "/vehicles", v, origin=self.origin, extra=auth)[0], 201)

        self.stop_listener()
        self.start_listener()
        # Independent clients sign into the same persistent database.
        status, _, fresh = self.call("POST", "/login", creds, origin=self.origin)
        self.assertEqual(status, 200)
        status, vehicles, _ = self.call("GET", "/garage", extra={"Cookie": fresh.split(";", 1)[0]})
        self.assertEqual(status, 200)
        self.assertEqual(len(vehicles), 1)
        self.assertEqual(vehicles[0]["model"], "Truck")
        status, _, cleared = self.call("POST", "/logout", {}, origin=self.origin, extra=auth)
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", cleared)
        self.assertIn("Secure", cleared.split("; "))
        self.assertEqual(self.call("GET", "/garage", extra=auth)[0], 401)



class StartupSignupFlow(unittest.TestCase):
    def test_signup_defaults_and_overrides_through_server_entrypoint(self):
        origin = "https://garage.example.test"
        creds = {"email": "owner@example.test", "password": "long example password"}
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "garage.sqlite3"
            cases = (
                (None, None, True),
                (origin, None, False),
                (origin, "1", True),
                (None, "0", False),
            )
            for index, (private_url, setting, allowed) in enumerate(cases):
                with self.subTest(private_url=private_url, signup_setting=setting):
                    env = dict(os.environ, GARAGELOG_DB=str(db), PORT="0")
                    env.pop("GARAGELOG_PRIVATE_ORIGIN", None)
                    env.pop("GARAGELOG_ALLOW_SIGNUP", None)
                    if private_url:
                        env["GARAGELOG_PRIVATE_ORIGIN"] = private_url
                    if setting is not None:
                        env["GARAGELOG_ALLOW_SIGNUP"] = setting
                    output = Path(directory) / f"startup-{index}.log"
                    with output.open("wb") as log, subprocess.Popen(
                        [sys.executable, str(Path(server.__file__).resolve())],
                        env=env, stdout=log, stderr=subprocess.STDOUT,
                    ) as process:
                        try:
                            deadline = time.monotonic() + 5
                            while True:
                                contents = output.read_text(errors="replace")
                                match = re.search(r"\(listener: 127\.0\.0\.1:([1-9][0-9]*)\)", contents)
                                if match:
                                    break
                                if process.poll() is not None or time.monotonic() >= deadline:
                                    self.fail(f"GarageLog did not report its bound port: {contents}")
                                time.sleep(0.02)
                            port = int(match[1])
                            expected_url = private_url or f"http://127.0.0.1:{port}"
                            self.assertIn(f"GarageLog: {expected_url} (listener:", contents)
                            headers = {"Content-Type": "application/json"}
                            if private_url:
                                headers.update(Host="garage.example.test", Origin=private_url)

                            def call(method, endpoint, data=None):
                                http = HTTPConnection("127.0.0.1", port, timeout=4)
                                try:
                                    http.request(method, "/api" + endpoint,
                                                 json.dumps(data) if data is not None else None, headers)
                                    response = http.getresponse()
                                    return response.status, json.load(response)
                                finally:
                                    http.close()

                            self.assertEqual(call("GET", "/session"),
                                             (200, {"user": None, "allowSignup": allowed}))
                            registration = creds if index == 0 else {
                                **creds, "email": f"signup-{index}@example.test",
                            }
                            self.assertEqual(call("POST", "/register", registration)[0],
                                             200 if allowed else 403)
                            if index != 0:
                                self.assertEqual(call("POST", "/login", creds)[0], 200)
                        finally:
                            if process.poll() is None:
                                process.terminate()
                                try:
                                    process.wait(timeout=4)
                                except subprocess.TimeoutExpired:
                                    process.kill()
                                    process.wait()


if __name__ == "__main__":
    unittest.main()
