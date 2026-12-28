"""Tests de los encabezados de seguridad y el healthcheck /salud."""


def test_headers_de_seguridad(client):
    resp = client.get('/api/health')
    assert resp.headers['X-Content-Type-Options'] == 'nosniff'
    assert resp.headers['X-Frame-Options'] == 'DENY'
    assert resp.headers['Referrer-Policy'] == 'same-origin'
    assert 'camera=()' in resp.headers['Permissions-Policy']
    assert "default-src 'self'" in resp.headers['Content-Security-Policy']


def test_salud_ok(client):
    resp = client.get('/salud')
    assert resp.status_code == 200
    assert resp.get_json()['status'] == 'ok'
