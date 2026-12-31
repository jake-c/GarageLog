"""Read-only, loopback-only smoke check before making a private pilot available."""
import argparse
import json
import os
from html.parser import HTMLParser
from http.client import HTTPConnection, HTTPException
from urllib.parse import urlsplit

from server import private_origin


class BuildPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.mode = None
        self.modules = []
        self.styles = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and attrs.get("name") == "garagelog-build-mode":
            self.mode = attrs.get("content")
        if tag == "script" and attrs.get("type") == "module" and attrs.get("src"):
            self.modules.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet" and attrs.get("href"):
            self.styles.append(attrs["href"])


def check(port, origin=None):
    origin = private_origin(origin)
    host = origin.removeprefix("https://") if origin else f"127.0.0.1:{port}"

    def get(path):
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", path, headers={"Host": host})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"{path} returned HTTP {response.status}")
            return response.read()
        finally:
            conn.close()

    if json.loads(get("/api/health")) != {"ok": True}:
        raise ValueError("Backend database is not ready.")
    session = json.loads(get("/api/session"))
    if not isinstance(session, dict) or session.get("user") is not None or not isinstance(session.get("allowSignup"), bool):
        raise ValueError("Unexpected unauthenticated session response.")
    if origin and session["allowSignup"]:
        raise ValueError("Private pilot still has open registrations.")
    page = BuildPage()
    page.feed(get("/").decode("utf-8"))
    if page.mode != "production":
        raise ValueError("Expected the account build. Run npm run build (not --mode preview).")
    if not page.modules or not page.styles:
        raise ValueError("Built frontend assets are missing from the page.")
    for asset in page.modules + page.styles:
        parsed = urlsplit(asset)
        if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or not asset.startswith("/assets/"):
            raise ValueError("Unexpected frontend asset path.")
        if not get(asset):
            raise ValueError("A frontend asset is empty.")
    return session["allowSignup"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=os.environ.get("PORT", "8765"))
    parser.add_argument("--origin", default=os.environ.get("GARAGELOG_PRIVATE_ORIGIN"),
                        help="Exact configured HTTPS origin; used only as the loopback Host header.")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")
    try:
        signup = check(args.port, args.origin)
    except (OSError, HTTPException, ValueError, TypeError) as exc:
        parser.exit(1, f"Pilot check failed: {exc}\n")
    print(f"Ready on loopback: database and account frontend OK; signup {'open' if signup else 'closed'}.")
    print("This does not check HTTPS, proxy access restrictions, sign-in or writes.")


if __name__ == "__main__":
    main()
