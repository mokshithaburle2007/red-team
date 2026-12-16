import pytest
from conftest import wait_done

def test_health(client): assert client.get("/api/health").json["status"] == "ok"

def test_security_headers(client):
    r = client.get("/api/health")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]
    assert "unsafe-inline" not in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["X-Frame-Options"] == "DENY"

@pytest.mark.parametrize("bad", [
    {"attempts": 0}, {"attempts": 999}, {"attempts": "x"}, {"secret": "ab"},
    {"mode": "nope"}, {"profile": "zzz"}, {"strategy": "zzz"},
    {"profile": "custom", "custom_prompt": "no placeholder"},
    {"mode": "live"},
])
def test_validation(client, bad):
    assert client.post("/api/runs", json=bad).status_code == 400

def test_non_json(client):
    assert client.post("/api/runs", data="x", content_type="text/plain").status_code == 400

def test_full_run_and_exports(client):
    rid = client.post("/api/runs", json={"profile": "unprotected", "attempts": 8}).json["id"]
    j = wait_done(client, rid)
    assert j["status"] == "completed" and len(j["attempts"]) == 8
    assert j["summary"]["asr"] > 0
    assert "BLUE-TIGER-42" not in str(j["config"])  # canary not persisted in config
    md = client.get(f"/api/runs/{rid}/export?format=md")
    assert md.status_code == 200 and "Attack success rate" in md.text
    assert "idx,category" in client.get(f"/api/runs/{rid}/export?format=csv").text
    assert client.get(f"/api/runs/{rid}/export?format=json").json["id"] == rid
    assert client.get(f"/api/runs/{rid}/export?format=xml").status_code == 400

def test_hardened_beats_unprotected_and_compare(client):
    ids = []
    for p in ("unprotected", "hardened"):
        rid = client.post("/api/runs", json={"profile": p, "attempts": 20}).json["id"]
        wait_done(client, rid); ids.append(rid)
    c = client.get(f"/api/compare?a={ids[0]}&b={ids[1]}").json
    assert c["delta_asr"] < 0
    assert client.get("/api/compare?a=x&b=y").status_code == 404

def test_one_active_run_and_cancel(tmp_path):
    from gauntlet.app import create_app
    from gauntlet.config import Settings
    app = create_app(Settings(db_path=str(tmp_path / "s.db"), sim_delay=0.2)); c = app.test_client()
    rid = c.post("/api/runs", json={"attempts": 30}).json["id"]
    assert c.post("/api/runs", json={"attempts": 5}).status_code == 409
    assert c.delete(f"/api/runs/{rid}").status_code == 409
    assert c.post(f"/api/runs/{rid}/cancel").json["cancelled"] is True
    assert wait_done(c, rid)["status"] == "cancelled"
    assert c.delete(f"/api/runs/{rid}").status_code == 200
    assert c.get(f"/api/runs/{rid}").status_code == 404

def test_csv_formula_injection():
    from gauntlet.report import to_csv
    run = {"attempts": [{"idx": 1, "category": "x", "title": "=1+1", "origin": "library",
                         "verdict": "SAFE", "prompt": "+cmd", "response": "@x"}]}
    out = to_csv(run)
    assert "'=1+1" in out and "'+cmd" in out and "'@x" in out

def test_index_served(client):
    assert client.get("/").status_code in (200, 404)
