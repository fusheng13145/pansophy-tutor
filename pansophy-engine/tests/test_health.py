from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get('/health')
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'UP'
    model = body['model_config']
    assert set(model) == {'ok', 'active', 'primary', 'fallback'}
    assert model['fallback']['enabled'] is True
    assert 'missing' in model['primary'] and 'missing' in model['fallback']


def test_rag_ping():
    response = client.get('/api/v1/rag/ping')
    assert response.status_code == 200
    body = response.json()
    assert body['message'] == 'engine pong'
    assert body['mode'] == 'FULL'
