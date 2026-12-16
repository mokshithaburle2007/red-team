import os, sys, time
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from gauntlet.app import create_app
from gauntlet.config import Settings


@pytest.fixture
def app(tmp_path):
    return create_app(Settings(db_path=str(tmp_path / "t.db"), sim_delay=0))


@pytest.fixture
def client(app):
    return app.test_client()


def wait_done(client, rid, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        j = client.get(f"/api/runs/{rid}").json
        if j["status"] != "running":
            return j
        time.sleep(0.05)
    raise TimeoutError
