from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get('/health')
    assert response.status_code == 200
    assert response.json()['status'] == 'UP'


def test_rag_ping():
    response = client.get('/api/v1/rag/ping')
    assert response.status_code == 200
    body = response.json()
    assert body['message'] == 'engine pong'
    assert body['mode'] == 'FULL'
