import json
import os
import stat
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from electeds.agent import GitHubIdentity, federated


@pytest.fixture
def issuer():
    """A stand-in for the runner's OIDC token endpoint: answers each request with the next token, and records it."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, self.headers["Authorization"]))
            body = json.dumps({"value": f"jwt-{len(requests)}"}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/token?api-version=2.0", requests
    server.shutdown()


def test_identity(issuer, monkeypatch, tmp_path):
    url, requests = issuer
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_URL", url)
    monkeypatch.setenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "runner-secret")
    monkeypatch.setenv("ANTHROPIC_FEDERATION_RULE_ID", "fdrl_x")
    monkeypatch.delenv("ANTHROPIC_IDENTITY_TOKEN_FILE", raising=False)
    assert federated()

    path = tmp_path / "identity" / "token"
    with GitHubIdentity(path) as identity:
        assert (path.read_text(), stat.S_IMODE(path.stat().st_mode)) == ("jwt-1", 0o600)
        assert os.environ["ANTHROPIC_IDENTITY_TOKEN_FILE"] == str(path)
        assert [k for k in ("ACTIONS_ID_TOKEN_REQUEST_URL", "ACTIONS_ID_TOKEN_REQUEST_TOKEN") if k in os.environ] == []
        assert not federated()
        identity.write()
        assert path.read_text() == "jwt-2"
    assert not path.exists()
    assert requests == [
        ("/token?api-version=2.0&audience=https%3A%2F%2Fapi.anthropic.com", "Bearer runner-secret"),
    ] * 2


def test_not_federated(monkeypatch):
    monkeypatch.delenv("ACTIONS_ID_TOKEN_REQUEST_URL", raising=False)
    monkeypatch.setenv("ANTHROPIC_FEDERATION_RULE_ID", "fdrl_x")
    assert not federated()
