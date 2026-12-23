"""A Gitea API stand-in, so routes.py renders real tea output from made-up data.

serve() starts one server for the whole run on a free local port; config()
writes a tea login for it. Only the endpoints the tea cases call exist.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

USER = {"id": 1, "login": "alex.example", "full_name": "Alex Example",
        "email": "alex@example.invalid", "avatar_url": ""}
LABELS = ["Kind/Bug", "Kind/Feature", "Kind/Testing", "Kind/Documentation", "Kind/Enhancement"]


def issue(number, title, body="", labels=(), comments=0):
    return {"id": 100 + number, "number": number, "title": title, "body": body, "state": "open",
            "user": USER, "assignees": [], "milestone": None, "comments": comments,
            "labels": [{"id": LABELS.index(name) + 1, "name": name, "color": "ee0701"}
                       for name in labels],
            "pull_request": None, "closed_at": None,
            "created_at": "2026-11-02T09:15:00Z", "updated_at": "2026-11-03T10:00:00Z",
            "html_url": f"BASE/acme/service/issues/{number}",
            "repository": {"id": 1, "name": "service", "owner": "acme", "full_name": "acme/service"}}


BODY = """## Goal

Each service reports whether it is up, so that Docker Compose can start services in the right \
order and restart broken ones. Today only the database has a healthcheck (`pg_isready`).

## Proposed approach

### Backend: Spring Boot Actuator

Actuator is already a dependency, so no new library is needed. Expose `/actuator/health` and \
probe it from Compose:

```yaml
healthcheck:
  test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health"]
  interval: 10s
```

### Frontend

- serve a static `/healthz` from nginx
- probe it with `wget -q --spider`

See the [Compose healthcheck reference](https://docs.docker.com/reference/compose-file/services/#healthcheck) \
for the options.
"""


def comment(number, login, body, at):
    return {"id": number, "user": {**USER, "login": login}, "body": body,
            "created_at": at, "updated_at": at, "html_url": ""}


REPO = "/api/v1/repos/acme/service"
ROUTES = {
    "/api/v1/version": {"version": "1.22.0"},
    f"{REPO}/issues": [issue(n, title, labels=labels) for n, title, labels in [
        (12, "fix: retry the export when the storage token expired", ["Kind/Bug"]),
        (11, "feat: show fiscal years and create new ones under /fiscal-years", ["Kind/Feature"]),
        (10, "chore: add a Postman collection for the backend API", []),
        (9, "test: open the exports on Windows (epic #4)", ["Kind/Testing"]),
        (8, "docs: describe the deployment of the preview stage", ["Kind/Documentation"]),
    ]],
    f"{REPO}/issues/7": issue(7, "chore: add health checks for frontend and backend", BODY,
                              ["Kind/Enhancement"], comments=2),
    f"{REPO}/issues/7/comments": [
        comment(1, "sam.sample", "Agreed. The CI run for the backend check is here: "
                "[backend / check](BASE/acme/service/actions/runs/53/jobs/0)", "2026-11-04T08:00:00Z"),
        comment(2, "alex.example", "Done in #13. Closing once the preview stage shows all "
                "services healthy.", "2026-11-05T17:30:00Z"),
    ],
    f"{REPO}/issues/7/reactions": [],
}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        found = urlparse(self.path).path in ROUTES
        body = ROUTES.get(urlparse(self.path).path, {"message": "not found"})
        data = json.dumps(body).replace("BASE", f"http://{self.headers['Host']}").encode()
        self.send_response(200 if found else 404)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


_server = None


def serve():
    """The port of the run's server, started on first use."""
    global _server
    if _server is None:
        _server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=_server.serve_forever, daemon=True).start()
    return _server.server_address[1]


def config(xdg_home, port):
    """A tea login named `mock` for the server, under XDG_CONFIG_HOME."""
    target = Path(xdg_home) / "tea/config.yml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f"logins:\n- name: mock\n  url: http://127.0.0.1:{port}\n"
                      "  token: 0123456789abcdef0123456789abcdef01234567\n"
                      "  default: true\n  user: alex.example\n")
