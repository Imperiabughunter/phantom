"""What each kind of decoy runs. Kinds not listed here start the profile's own image as it is."""
from pathlib import Path

from app.modules.nerve.provider import Service

PYTHON = "docker.io/library/python:3.13-alpine"
WEB = (Path(__file__).parent / "web.py").read_text()

SERVICES = {
    "web_app": Service(PYTHON, 8080, "http", ("python", "-c", WEB, "8080", "web_app")),
    "api_server": Service(PYTHON, 8081, "http", ("python", "-c", WEB, "8081", "api_server")),
    # Cowrie plays an SSH server and a shell; it runs nothing of what is typed.
    "ssh_server": Service(
        "docker.io/cowrie/cowrie:3.1.13@sha256:fc0be12a90824fbda8d0b943a1402f23f75c001371b71b4021d7eef5fdbdddb6",
        2222, "ssh", env={"COWRIE_HONEYPOT_LOGTYPE": "plain"}, public=True,
    ),
}
SSH_LOG = "/cowrie/cowrie-git/var/log/cowrie/cowrie.json"
