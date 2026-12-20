import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from proxies_vision import ProxiesVision, ProxiesVisionError


@pytest.fixture
def api():
    """A local server that records each request and answers what the test set."""
    seen, answer = [], {"status": 200, "body": {}, "headers": {}}

    class Handler(BaseHTTPRequestHandler):
        def handle_any(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            seen.append((self.command, self.path, json.loads(raw) if raw else None, dict(self.headers)))
            self.send_response(answer["status"])
            for k, v in answer["headers"].items():
                self.send_header(k, v)
            self.end_headers()
            if answer["body"] is not None:
                self.wfile.write(json.dumps(answer["body"]).encode())

        do_GET = do_POST = do_DELETE = handle_any

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield ProxiesVision("pv_test", base_url=f"http://127.0.0.1:{server.server_port}"), seen, answer
    server.shutdown()
    server.server_close()


def test_sends_the_key(api):
    pv, seen, _ = api
    pv.account()
    method, path, _, headers = seen[0]
    assert (method, path) == ("GET", "/api/dashboard/overview")
    assert headers["Authorization"] == "Bearer pv_test"
    assert "pv_test" not in repr(pv)


def test_gb_left(api):
    pv, _, answer = api
    answer["body"] = {"upstream_bandwidth_gb": "25.0", "upstream_used_gb": "23.5"}
    assert pv.gb_left() == 1.5
    answer["body"] = {"upstream_bandwidth_gb": None, "upstream_used_gb": None}
    assert pv.gb_left() == 0


def test_generate(api):
    pv, seen, answer = api
    answer["body"] = {"proxies": ["http://u:p@h:1"]}
    assert pv.generate(country="DE") == ["http://u:p@h:1"]
    assert seen[0][2] == {"count": 1, "protocol": "http", "session_type": "rotating", "country": "DE"}
    pv.generate(5, country="US", asn=7922, sticky_minutes=30, protocol="socks5")
    assert seen[1][2] == {
        "count": 5, "protocol": "socks5", "session_type": "sticky", "session_minutes": 30, "country": "US", "asn": "7922",
    }
    pv.generate(country="US", zip_code=10001)
    assert seen[2][2]["zip"] == "10001"


def test_reseller(api):
    pv, seen, answer = api
    pv.reseller.create_sub_user("Shop A", 5)
    pv.reseller.add_gb(42, 2.5)
    answer.update(status=204, body=None)
    assert pv.reseller.deactivate(42) is None
    assert [s[:3] for s in seen] == [
        ("POST", "/api/reseller/sub-users", {"label": "Shop A", "gb_allocated": 5}),
        ("POST", "/api/reseller/sub-users/42/add-gb", {"gb": 2.5}),
        ("DELETE", "/api/reseller/sub-users/42", None),
    ]


def test_errors(api):
    pv, _, answer = api
    answer.update(status=402, body={"detail": "Insufficient balance"})
    with pytest.raises(ProxiesVisionError) as e:
        pv.buy_gb(10)
    assert e.value.status == 402 and e.value.detail == "Insufficient balance"
    answer.update(status=422, body={"detail": [{"loc": ["body", "gb_amount"], "msg": "too small"}]})
    with pytest.raises(ProxiesVisionError, match="gb_amount: too small"):
        pv.buy_gb(0)


def test_does_not_follow_redirects_with_the_key(api):
    pv, seen, answer = api
    answer.update(status=302, headers={"Location": "/elsewhere"})
    with pytest.raises(ProxiesVisionError):
        pv.account()
    assert len(seen) == 1


def test_needs_a_key_and_https(monkeypatch):
    monkeypatch.delenv("PV_API_KEY", raising=False)
    with pytest.raises(ValueError):
        ProxiesVision()
    with pytest.raises(ValueError):
        ProxiesVision("pv_x", base_url="http://example.com")
