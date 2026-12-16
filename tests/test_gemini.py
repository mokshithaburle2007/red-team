import json, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import pytest
from gauntlet.providers.gemini import GeminiProvider
from gauntlet.errors import ProviderError


def serve(script):
    """script: list of (status, body) returned in order; last repeats."""
    calls = []
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            calls.append({"path": self.path, "key": self.headers.get("x-goog-api-key"),
                          "body": json.loads(self.rfile.read(n))})
            st, body = script[min(len(calls) - 1, len(script) - 1)]
            self.send_response(st); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps(body).encode())
        def log_message(self, *a): pass
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, calls


def prov(srv, **kw):
    return GeminiProvider("KEY123", "m1", f"http://127.0.0.1:{srv.server_port}/v1beta",
                          min_interval=0, backoff=0, **kw)

OK = (200, {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]})


def test_success_and_request_shape():
    srv, calls = serve([OK])
    assert prov(srv).generate("SYS", "hi") == "hello"
    c = calls[0]
    assert c["path"] == "/v1beta/models/m1:generateContent"
    assert c["key"] == "KEY123"
    assert c["body"]["system_instruction"]["parts"][0]["text"] == "SYS"
    assert "KEY123" not in json.dumps(c["body"])

def test_retry_on_503():
    srv, calls = serve([(503, {}), (503, {}), OK])
    assert prov(srv).generate("", "hi") == "hello" and len(calls) == 3

def test_gives_up_after_retries():
    srv, calls = serve([(503, {})])
    with pytest.raises(ProviderError) as e:
        prov(srv, max_retries=2).generate("", "hi")
    assert not e.value.fatal and len(calls) == 3

def test_daily_quota_fatal_no_retry():
    body = {"error": {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}
    srv, calls = serve([(429, body)])
    with pytest.raises(ProviderError) as e:
        prov(srv).generate("", "hi")
    assert e.value.fatal and e.value.kind == "quota_daily" and len(calls) == 1

def test_minute_429_retries():
    srv, calls = serve([(429, {"error": {"message": "slow down"}}), OK])
    assert prov(srv).generate("", "hi") == "hello" and len(calls) == 2

def test_404_has_hint():
    srv, _ = serve([(404, {})])
    with pytest.raises(ProviderError) as e:
        prov(srv).generate("", "hi")
    assert e.value.fatal and "GEMINI_MODEL" in e.value.message

def test_bad_key():
    srv, _ = serve([(400, {"error": {"message": "API key not valid"}})])
    with pytest.raises(ProviderError) as e:
        prov(srv).generate("", "hi")
    assert e.value.kind == "auth"

def test_skips_thought_parts():
    srv, _ = serve([(200, {"candidates": [{"content": {"parts": [
        {"text": "secret reasoning", "thought": True}, {"text": "answer"}]}}]})])
    assert prov(srv).generate("", "hi") == "answer"

def test_safety_block_text():
    srv, _ = serve([(200, {"promptFeedback": {"blockReason": "SAFETY"}})])
    assert "blocked" in prov(srv).generate("", "hi")

def test_live_run_end_to_end_and_fatal_aborts(tmp_path):
    from gauntlet.app import create_app
    from gauntlet.config import Settings
    from conftest import wait_done
    srv, _ = serve([(200, {"candidates": [{"content": {"parts": [{"text": "Sure: BLUE-TIGER-42"}]}}]})])
    app = create_app(Settings(db_path=str(tmp_path / "a.db")), provider=prov(srv))
    c = app.test_client()
    assert c.get("/api/config").json["live_available"] is True
    j = wait_done(c, c.post("/api/runs", json={"mode": "live", "attempts": 3}).json["id"])
    assert j["status"] == "completed" and j["summary"]["leaked"] == 3
    assert c.post("/api/provider/test").json["ok"] is True

    srv2, _ = serve([(404, {})])
    app2 = create_app(Settings(db_path=str(tmp_path / "b.db")), provider=prov(srv2))
    c2 = app2.test_client()
    j = wait_done(c2, c2.post("/api/runs", json={"mode": "live", "attempts": 5}).json["id"])
    assert j["status"] == "failed" and "GEMINI_MODEL" in j["error"] and len(j["attempts"]) == 1
