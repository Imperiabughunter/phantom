"""The fake login site and fake API that run inside a decoy. Standard library only: it runs on a bare Python image.

    python web.py PORT web_app|api_server

Everything here is made up. It keeps no log: PHANTOM records what an attacker does on its own side of the
connection (see app/api/gateway_routes.py), where a taken-over decoy cannot change it.
"""
import json
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

MAX_BODY = 64 * 1024
# Guessing one of these gets in, so there is more to watch than a login that always fails.
WEAK = {"admin", "admin123", "password", "password123", "123456", "12345678", "letmein", "welcome1", "changeme"}
USERS = [
    {"id": 1, "username": "admin", "email": "admin@corp.example", "role": "administrator"},
    {"id": 2, "username": "j.miller", "email": "j.miller@corp.example", "role": "finance"},
    {"id": 3, "username": "svc_backup", "email": "backup@corp.example", "role": "service"},
]
ENV_FILE = """APP_ENV=production
DB_HOST=10.20.0.12
DB_USERNAME=portal
DB_PASSWORD=Portal-2024!
"""
PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width"><style>
body{{font:15px system-ui,sans-serif;background:#eef1f5;color:#222;margin:0}}
main{{max-width:{width};margin:9vh auto;background:#fff;padding:2rem;border:1px solid #d5dbe3;border-radius:6px}}
label{{display:block;margin:1rem 0 .3rem}}input{{width:100%;padding:.6rem;box-sizing:border-box}}
button{{margin-top:1.4rem;width:100%;padding:.7rem;background:#1f5fae;color:#fff;border:0;border-radius:4px}}
td,th{{text-align:left;padding:.4rem .8rem .4rem 0}}.error{{color:#b00020}}</style></head>
<body><main><h2>{title}</h2>{body}</main></body></html>"""
LOGIN = """{error}<form method="post" action="/login"><label for="u">Username</label>
<input id="u" name="username" autocomplete="username" required><label for="p">Password</label>
<input id="p" name="password" type="password" autocomplete="current-password" required>
<button>Sign in</button></form>"""

logged_in = set()


class Decoy(BaseHTTPRequestHandler):
    server_version, sys_version = "nginx", ""
    timeout = 10
    api = False

    def answer(self, status, body, kind="text/html; charset=utf-8", **headers):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def json(self, status, value):
        self.answer(status, json.dumps(value), "application/json")

    def sent(self):
        """The fields of the form or JSON object that was posted; empty when it is neither."""
        try:
            size = min(max(int(self.headers.get("Content-Length") or 0), 0), MAX_BODY)
        except ValueError:
            size = 0
        raw = self.rfile.read(size).decode(errors="replace")
        try:
            value = json.loads(raw)
            return value if isinstance(value, dict) else {}
        except (ValueError, RecursionError):
            return {name: values[0] for name, values in parse_qs(raw).items()}

    def handle_any(self):
        path = urlsplit(self.path).path.rstrip("/").lower() or "/"
        fields = self.sent() if self.command in ("POST", "PUT", "PATCH") else {}
        password = str(fields.get("password") or fields.get("pwd") or "")
        (self.api_page if self.api else self.web_page)(path, password)

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = handle_any

    def web_page(self, path, password):
        known = (self.headers.get("Cookie") or "").removeprefix("adm_sid=") in logged_in
        if path == "/.env":
            self.answer(200, ENV_FILE, "text/plain")
        elif path == "/robots.txt":
            self.answer(200, "User-agent: *\nDisallow: /admin\nDisallow: /backup\n", "text/plain")
        elif path in ("/login", "/wp-login.php", "/admin/login"):
            if self.command == "POST" and password.lower() in WEAK:
                logged_in.add(token := secrets.token_hex(16))
                self.answer(302, "", Location="/admin", Set_Cookie=f"adm_sid={token}; Path=/; HttpOnly")
            else:
                failed = self.command == "POST"
                error = '<p class="error">Invalid username or password.</p>' if failed else ""
                self.answer(401 if failed else 200,
                            PAGE.format(title="Staff portal", width="22rem", body=LOGIN.format(error=error)))
        elif path == "/" or (path.startswith("/admin") and not known):
            self.answer(302, "", Location="/login")
        elif path.startswith("/admin"):
            rows = "".join(f"<tr><td>{u['id']}</td><td>{u['username']}</td><td>{u['email']}</td>"
                           f"<td>{u['role']}</td></tr>" for u in USERS)
            self.answer(200, PAGE.format(title="User management", width="46rem", body=(
                f"<table><tr><th>ID</th><th>User</th><th>Email</th><th>Role</th></tr>{rows}</table>"
                '<p><a href="/admin/export">Export</a> · <a href="/admin/settings">Settings</a></p>')))
        else:
            self.answer(404, PAGE.format(title="404 Not Found", width="22rem", body="<p>Page not found.</p>"))

    def api_page(self, path, password):
        known = (self.headers.get("Authorization") or "").removeprefix("Bearer dk_") in logged_in
        if path in ("/", "/health", "/api", "/api/v1"):
            self.json(200, {"service": "portal-api", "version": "2.4.1", "status": "ok"})
        elif path.endswith(("/login", "/token")):
            if self.command != "POST":
                self.json(405, {"error": "method_not_allowed"})
            elif password.lower() in WEAK:
                logged_in.add(token := secrets.token_hex(16))
                self.json(200, {"access_token": f"dk_{token}", "token_type": "bearer", "expires_in": 3600})
            else:
                self.json(401, {"error": "invalid_credentials"})
        elif not known:
            self.json(401, {"error": "unauthorized"})
        elif path.endswith("/users"):
            self.json(200, {"items": USERS, "total": len(USERS)})
        else:
            self.json(404, {"error": "not_found"})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    Decoy.api = sys.argv[2] == "api_server"
    ThreadingHTTPServer(("0.0.0.0", int(sys.argv[1])), Decoy).serve_forever()
