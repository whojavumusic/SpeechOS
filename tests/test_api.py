from fastapi.testclient import TestClient

from api.main import app


client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_execute_basic():
    payload = {"utterance": "open Safari"}
    r = client.post("/execute", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert "intent" in body
    assert body["intent"]["text"].lower().startswith("open")
