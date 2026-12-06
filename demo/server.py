"""Loopback-only demo server. Uses a per-account SQLite garage and opaque sessions."""
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
DB = Path(os.environ.get("GARAGELOG_DB", HERE / "garage.sqlite3"))
DIST = HERE / "dist"
DUMMY_SALT = b"garagelog-dummy!!"
LIFETIME = 86_400 * 7


class ApiError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


def connect():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def initialize():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS account(id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL,
          salt BLOB NOT NULL, password BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS session(digest TEXT PRIMARY KEY, account_id TEXT NOT NULL
          REFERENCES account(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS vehicle(id TEXT PRIMARY KEY, owner TEXT NOT NULL
          REFERENCES account(id) ON DELETE CASCADE, year INTEGER NOT NULL, make TEXT NOT NULL,
          model TEXT NOT NULL, mileage INTEGER NOT NULL, nickname TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS vehicle_owner ON vehicle(owner);
        CREATE TABLE IF NOT EXISTS record(id TEXT PRIMARY KEY, vehicle TEXT NOT NULL
          REFERENCES vehicle(id) ON DELETE CASCADE, kind TEXT NOT NULL, data TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS record_vehicle ON record(vehicle);
        """)


def passwd(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def uid():
    return secrets.token_hex(16)


def string(data, key, limit, optional=False):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ApiError(400, f"Enter a valid {key}.")
    return value.strip()


def number(data, key, lo=0, hi=2_000_000, optional=False):
    value = data.get(key)
    if optional and value in ("", None):
        return None
    if type(value) is not int or not lo <= value <= hi:
        raise ApiError(400, f"Enter a valid {key}.")
    return value


def day(data, key, optional=False):
    value = string(data, key, 10, optional)
    if value:
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ApiError(400, f"Enter a valid {key}.") from None
    return value


def garage(c, owner):
    vehicles = []
    for row in c.execute("SELECT id,year,make,model,mileage,nickname FROM vehicle WHERE owner=? ORDER BY rowid", (owner,)):
        v = dict(row)
        v.update(maintenance=[], problems=[])
        for rec in c.execute("SELECT id,kind,data FROM record WHERE vehicle=? ORDER BY rowid DESC", (v["id"],)):
            v[rec["kind"]].append({**json.loads(rec["data"]), "id": rec["id"]})
        vehicles.append(v)
    return vehicles


class Handler(BaseHTTPRequestHandler):
    def valid_host(self):
        return bool(re.fullmatch(r"(?:127\.0\.0\.1|localhost)(?::[0-9]{1,5})?", self.headers.get("Host", "")))

    def do_GET(self):
        if not self.valid_host():
            self.send_error(403)
            return
        self.request_api() if self.path.startswith("/api/") else self.static()

    def do_POST(self):
        self.request_api()

    def do_PATCH(self):
        self.request_api()

    def static(self):
        path = urlsplit(self.path).path
        dest = (DIST / (path.lstrip("/") or "index.html")).resolve()
        if not dest.is_relative_to(DIST) or not dest.is_file():
            self.send_error(404)
            return
        raw = dest.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mimetypes.guess_type(dest)[0] or "application/octet-stream")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        if self.headers.get_content_type() != "application/json":
            raise ApiError(415, "Send JSON.")
        try:
            size = int(self.headers.get("Content-Length", ""))
            if not 1 <= size <= 64 * 1024:
                raise ValueError
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            raise ApiError(400, "Invalid request.") from None
        return data

    def token_digest(self):
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
            token = cookies["garage_session"].value
            return digest(token) if re.fullmatch(r"[A-Za-z0-9_-]{43}", token) else ""
        except Exception:
            return ""

    def request_api(self):
        cookie = None
        try:
            if not self.valid_host():
                raise ApiError(403, "Open GarageLog locally.")
            if self.command != "GET":
                # JSON plus same-origin enforcement prevents browser cross-site mutations.
                if self.headers.get("Sec-Fetch-Site") == "cross-site":
                    raise ApiError(403, "Open GarageLog directly.")
                origin = self.headers.get("Origin")
                if origin and origin != "http://" + self.headers.get("Host", ""):
                    raise ApiError(403, "Open GarageLog directly.")
            with connect() as c:
                status, result, cookie = self.route(c, urlsplit(self.path).path)
        except ApiError as e:
            status, result = e.code, {"error": e.message}
        except (sqlite3.Error, OSError):
            status, result = 500, {"error": "GarageLog could not save your request."}
        raw = json.dumps(result).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(raw)))
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)

    def route(self, c, path):
        now = int(time.time())
        token_hash = self.token_digest()
        user = c.execute("""SELECT a.id,a.email FROM account a JOIN session s ON s.account_id=a.id
                 WHERE s.digest=? AND s.expires>?""", (token_hash, now)).fetchone()
        if self.command == "GET" and path == "/api/session":
            return 200, {"user": dict(user) if user else None}, None
        if self.command == "POST" and path in ("/api/register", "/api/login"):
            data = self.body()
            email = string(data, "email", 254).lower()
            password = data.get("password")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                raise ApiError(400, "Enter a valid email.")
            if not isinstance(password, str) or not 10 <= len(password) <= 128:
                raise ApiError(400, "Use 10 to 128 password characters.")
            if path.endswith("register"):
                account = uid()
                salt = secrets.token_bytes(16)
                try:
                    c.execute("INSERT INTO account VALUES(?,?,?,?)", (account, email, salt, passwd(password, salt)))
                except sqlite3.IntegrityError:
                    raise ApiError(409, "Could not create account. Try signing in.") from None
            else:
                saved = c.execute("SELECT * FROM account WHERE email=?", (email,)).fetchone()
                candidate = passwd(password, saved["salt"] if saved else DUMMY_SALT)
                if not saved or not hmac.compare_digest(candidate, saved["password"]):
                    raise ApiError(401, "Email or password is incorrect.")
                account = saved["id"]
            token = secrets.token_urlsafe(32)
            c.execute("DELETE FROM session WHERE expires<=? OR digest=?", (now, token_hash))
            c.execute("INSERT INTO session VALUES(?,?,?)", (digest(token), account, now + LIFETIME))
            return 200, {"user": {"id": account, "email": email}}, f"garage_session={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={LIFETIME}"
        if self.command == "POST" and path == "/api/logout":
            self.body()
            c.execute("DELETE FROM session WHERE digest=?", (token_hash,))
            return 200, {"ok": True}, "garage_session=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
        if not user:
            raise ApiError(401, "Sign in to open your garage.")
        owner = user["id"]
        if self.command == "GET" and path == "/api/garage":
            return 200, garage(c, owner), None
        if self.command == "POST" and path == "/api/vehicles":
            d = self.body()
            vid = uid()
            c.execute("INSERT INTO vehicle VALUES(?,?,?,?,?,?,?)", (vid, owner,
                number(d, "year", 1886, date.today().year + 2), string(d, "make", 55),
                string(d, "model", 55), number(d, "mileage"), string(d, "nickname", 70, True)))
            return 201, {"id": vid}, None
        match = re.fullmatch(r"/api/vehicles/([a-f0-9]{32})(?:/(maintenance|problems)(?:/([a-f0-9]{32}))?)?", path)
        if not match:
            raise ApiError(404, "Not found.")
        vid, kind, rid = match.groups()
        v = c.execute("SELECT mileage FROM vehicle WHERE id=? AND owner=?", (vid, owner)).fetchone()
        if not v:
            raise ApiError(404, "Vehicle not found.")
        d = self.body()
        if self.command == "PATCH" and not kind:
            mileage = number(d, "mileage", v["mileage"])
            c.execute("UPDATE vehicle SET mileage=MAX(mileage,?) WHERE id=? AND owner=?", (mileage, vid, owner))
            return 200, {"ok": True}, None
        if self.command == "POST" and kind and not rid:
            rec = {"title": string(d, "title", 100), "date": day(d, "date"),
                   "notes": string(d, "notes", 2000, True)}
            if kind == "maintenance":
                rec.update(mileage=number(d, "mileage"), nextMileage=number(d, "nextMileage", optional=True),
                           nextDate=day(d, "nextDate", True), costCents=number(d, "costCents", 0, 100_000_000, True))
                if rec["nextMileage"] is not None and rec["nextMileage"] <= rec["mileage"]:
                    raise ApiError(400, "Next due mileage must be above service mileage.")
                if rec["nextDate"] and rec["nextDate"] <= rec["date"]:
                    raise ApiError(400, "Next due date must be after the service date.")
                c.execute("UPDATE vehicle SET mileage=MAX(mileage,?) WHERE id=? AND owner=?",
                          (rec["mileage"], vid, owner))
            else:
                rec.update(hypotheses=string(d, "hypotheses", 2000, True), status="open", resolution="")
            rid = uid()
            c.execute("INSERT INTO record VALUES(?,?,?,?)", (rid, vid, kind, json.dumps(rec)))
            return 201, {"id": rid}, None
        if self.command == "PATCH" and kind == "problems" and rid:
            # Read and write the record in one serialized transaction so an edit
            # cannot accidentally overwrite a concurrent resolution.
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT data FROM record WHERE id=? AND vehicle=? AND kind='problems'", (rid, vid)).fetchone()
            if not row:
                raise ApiError(404, "Problem not found.")
            rec = json.loads(row["data"])
            fields = d.keys()
            if "status" in fields and fields <= {"status", "resolution"}:
                status = d["status"]
                if status not in ("open", "resolved"):
                    raise ApiError(400, "Choose a valid status.")
                rec.update(status=status, resolution=string(d, "resolution", 2000, True))
            elif fields and fields <= {"title", "hypotheses"}:
                if rec["status"] != "open":
                    raise ApiError(409, "Reopen this problem before editing it.")
                if "title" in fields:
                    rec["title"] = string(d, "title", 100)
                if "hypotheses" in fields:
                    rec["hypotheses"] = string(d, "hypotheses", 2000, True)
            else:
                raise ApiError(400, "Send problem details or a status update.")
            c.execute("UPDATE record SET data=? WHERE id=? AND vehicle=?", (json.dumps(rec), rid, vid))
            return 200, {"ok": True}, None
        raise ApiError(404, "Not found.")


if __name__ == "__main__":
    initialize()
    port = int(os.environ.get("PORT", "8765"))
    print(f"GarageLog: http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
