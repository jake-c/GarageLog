import json
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import HTTPCookieProcessor, Request, build_opener
from urllib.error import HTTPError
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
        self.assertEqual(self.call(owner, path, {"status":"resolved","resolution":"Replaced a worn link"}, "PATCH")[0],200)
        self.assertEqual(self.call(owner, path, {"title":"Changed after work"}, "PATCH")[0],409)
        _, data = self.call(owner, "/garage")
        self.assertEqual(data[0]["problems"][0], {**record,"status":"resolved","resolution":"Replaced a worn link"})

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


if __name__ == "__main__":
    unittest.main()
