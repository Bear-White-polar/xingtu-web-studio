from __future__ import annotations


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_basic_enhancement_endpoints_remain_functional(client, portrait_bytes):
    files = {"file": ("portrait.png", portrait_bytes, "image/png")}
    cases = [
        ("/api/equalize", {}),
        ("/api/sharpen", {"amount": "1.2"}),
        ("/api/sharpen", {"amount": "20"}),
        ("/api/smooth", {"level": "2"}),
        ("/api/dehaze", {"strength": "0.65"}),
    ]
    for path, data in cases:
        response = client.post(path, files=files, data=data)
        assert response.status_code == 200, path
        assert response.headers["content-type"] == "image/jpeg"
        assert len(response.content) > 1000
