"""Test setup: isolated SQLite DB, no real API keys, no SMTP, no Serper. Venues are registered through the real owner API."""
import json
import os
import tempfile
import uuid
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="konkanbite_test_")
os.environ["KB_SKIP_DOTENV"] = "1"
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
for k in ("GOOGLE_API_KEY", "XAI_API_KEY", "SMTP_HOST", "SERPER_API_KEY", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM"):
    os.environ[k] = ""
os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-only-1234567890"
os.environ["CHAT_RATE_LIMIT_PER_MINUTE"] = "1000"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "sample_venues.json"


@pytest.fixture(scope="session")
def client():
    from backend.main import create_app
    with TestClient(create_app("all")) as c:
        yield c


def register(client, name, email, password="Password123", owner=False):
    r = client.post("/api/auth/register-owner" if owner else "/api/auth/register", json={"name": name, "email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture(scope="session")
def venues(client):
    """Registers the test fixture venues, each with its own owner account. Returns {fixture_id: {'id', 'owner': headers}}."""
    out = {}
    for v in json.loads(FIXTURE.read_text()):
        headers = register(client, f"Owner of {v['name']}", f"owner.{v['id']}@example.com", owner=True)
        body = {k: v[k] for k in ("name", "area", "type", "cuisines", "meals", "open", "close", "closed_days", "capacity", "description", "menu", "sustainability")}
        body["sustainability"] = [{"criterion": e["criterion"], "evidence": e["evidence"]} for e in v.get("sustainability", [])]
        r = client.post("/api/owner/venues", json=body, headers=headers)
        assert r.status_code == 200, r.text
        out[v["id"]] = {"id": r.json()["id"], "owner": headers}
    return out


@pytest.fixture()
def tourist(client, venues):
    return register(client, "Test Visitor", f"visitor-{uuid.uuid4().hex[:8]}@example.com")


@pytest.fixture()
def tourist2(client, venues):
    return register(client, "Other Visitor", f"other-{uuid.uuid4().hex[:8]}@example.com")
