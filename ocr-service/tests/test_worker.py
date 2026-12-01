from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_does_not_require_worker_token():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ocr_requires_authentication():
    response = client.post("/internal/ocr")
    assert response.status_code in {401, 503}


def test_export_requires_authentication():
    response = client.post("/internal/export", json={
        "text": "नमस्कार",
        "formats": ["docx"],
        "approved": True,
    })
    assert response.status_code in {401, 503}
