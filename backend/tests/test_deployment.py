from app.db import master, scope, decrypt
from test_administration import tenant
from test_integration import platform
from test_fleet import inventory, activated
from fastapi.testclient import TestClient
from app.main import app


def test_release_links_and_email_boundaries(platform, tenant):
    client, code, _ = tenant
    sha = 'a' * 64
    release = {'android': {'url': 'https://downloads.example.org/driver-v1.apk', 'version': '1.0', 'sha256': sha}, 'linux': None}
    assert platform.put('/deployment', json=release).status_code == 200
    assert client.get('/deployment').json() == release
    assert client.put('/deployment', json=release).status_code == 403
    assert platform.put('/deployment', json={**release, 'android': {**release['android'], 'url': 'http://example.org/app.apk'}}).status_code == 422
    assert platform.post('/deployment/email', json={'recipient': 'outsider@example.org'}).status_code == 403
    assert client.post('/deployment/email', json={'recipient': 'outsider@example.org'}).status_code == 403
    assert platform.post('/deployment/email', json={'recipient': 'owner@example.com'}).status_code == 202
    assert client.post('/deployment/email', json={'recipient': 'owner@example.com'}).status_code == 202
    with master() as conn:
        mail = conn.execute("SELECT body FROM mail_outbox WHERE purpose='deployment_links' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert 'https://downloads.example.org/driver-v1.apk' in decrypt(mail['body'])
    with scope(code) as conn:
        mail = conn.execute("SELECT body FROM mail_outbox WHERE purpose='deployment_links' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert 'SHA-256: ' + sha in decrypt(mail['body'])


def test_no_unpublished_files_are_emailed(platform, tenant):
    client, _, _ = tenant
    assert platform.put('/deployment', json={'android': None, 'linux': None}).status_code == 200
    assert client.post('/deployment/email', json={'recipient': 'owner@example.com'}).status_code == 409


def test_activated_android_device_sees_published_update(platform, tenant):
    client, code, _ = tenant
    bus, driver, device = inventory(client)
    agent, _ = activated(client, code, bus, driver, device)
    assert agent.get('/device/release/android').json() == {'version': '', 'url': '', 'sha256': ''}
    sha = 'b' * 64
    release = {'android': {'url': 'https://downloads.example.org/driver-v2.apk', 'version': '0.7.9-pilot', 'sha256': sha}, 'linux': None}
    assert platform.put('/deployment', json=release).status_code == 200
    assert agent.get('/device/release/android').json() == release['android']
    assert client.get('/device/release/android').status_code == 401


def test_android_rollback_requires_installable_build_code(platform, tenant):
    client, code, _ = tenant
    bus, driver, device = inventory(client)
    agent, _ = activated(client, code, bus, driver, device)
    stable = {'url': 'https://downloads.example.org/stable.apk', 'version': '0.7.10-stable',
              'sha256': 'd'*64, 'action': 'rollback'}
    assert platform.put('/deployment', json={'android': stable}).status_code == 422
    stable['build_code'] = 24
    assert platform.put('/deployment', json={'android': stable}).status_code == 200
    assert agent.get('/device/release/android').json() == stable


def test_admin_app_release_feed_and_rollback_validation(platform, tenant):
    client, _, _ = tenant
    release = {'url': 'https://smartbus.example.org/downloads/admin.apk', 'version': '1.0.1',
               'sha256': 'e'*64, 'action': 'update', 'build_code': 2}
    payload = {'admin_platform': release, 'admin_client': {**release, 'url': 'https://smartbus.example.org/downloads/client.apk'}}
    assert platform.put('/deployment', json=payload).status_code == 200
    feed = client.get('/deployment/admin-releases')
    assert feed.status_code == 200
    assert feed.json() == {'platform': release, 'client': payload['admin_client'],
                           'linux_platform': None, 'linux_client': None,
                           'windows_platform': None, 'windows_client': None}
    linux_release = {'url': 'https://smartbus.example.org/downloads/client.deb', 'version': '0.1.4',
                     'sha256': 'f'*64, 'action': 'update'}
    assert platform.put('/deployment', json={**payload, 'admin_linux_client': linux_release}).status_code == 200
    assert client.get('/deployment/admin-releases').json()['linux_client'] == linux_release
    windows_release = {'url': 'https://smartbus.example.org/downloads/client.exe', 'version': '0.1.5',
                       'sha256': 'a'*64, 'action': 'update'}
    assert platform.put('/deployment', json={**payload, 'admin_linux_client': linux_release,
                                             'admin_windows_client': windows_release}).status_code == 200
    assert client.get('/deployment/admin-releases').json()['windows_client'] == windows_release
    assert platform.post('/deployment/email', json={'recipient': 'owner@example.com'}).status_code == 202
    with master() as conn:
        mail = conn.execute("SELECT body FROM mail_outbox WHERE purpose='deployment_links' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert 'https://smartbus.example.org/downloads/client.apk' in decrypt(mail['body'])
    assert 'https://smartbus.example.org/downloads/client.exe' in decrypt(mail['body'])
    assert client.put('/deployment', json=payload).status_code == 403
    invalid = {**release, 'action': 'rollback'}
    invalid.pop('build_code')
    assert platform.put('/deployment', json={'admin_platform': invalid}).status_code == 422


def test_activated_linux_device_sees_only_linux_release(platform, tenant):
    client, code, _ = tenant
    bus, driver, _ = inventory(client)
    linux = client.post('/fleet/devices', json={'name': 'Linux update box', 'serial_number': 'LINUX-UPDATE-1', 'platform': 'linux'}).json()['id']
    assert client.put('/fleet/buses/'+bus+'/assignment', json={'driver_id': driver, 'device_id': linux}).status_code == 200
    key = client.post('/fleet/devices/'+linux+'/activation').json()
    agent = TestClient(app)
    activation = agent.post('/device/activate', json={**{k: key[k] for k in ('workspace', 'device_id', 'activation_code')}, 'platform': 'linux'})
    assert activation.status_code == 200, activation.text
    agent.headers['Authorization'] = 'Bearer '+activation.json()['access_token']
    assert agent.get('/device/release/linux').json() == {'version': '', 'url': '', 'sha256': ''}
    release = {'android': None, 'linux': {'url': 'https://downloads.example.org/linux.tar.gz', 'version': '0.1.19-pilot', 'sha256': 'c'*64}}
    assert platform.put('/deployment', json=release).status_code == 200
    assert agent.get('/device/release/linux').json() == release['linux']
    assert agent.get('/device/release/android').status_code == 403


def test_device_deactivation_requires_admin_password(tenant):
    client, code, _ = tenant
    bus, driver, device = inventory(client)
    agent, _ = activated(client, code, bus, driver, device)
    assert client.get('/deployment/device-security').json() == {'configured': False}
    assert client.put('/deployment/device-security', json={'password': 'short'}).status_code == 422
    assert client.put('/deployment/device-security', json={'password': 'long-device-password-2026'}).status_code == 200
    assert client.get('/deployment/device-security').json() == {'configured': True}
    assert agent.post('/device/deactivate', json={'password': 'wrong'}).status_code == 403
    assert agent.get('/device/me').status_code == 200
    assert agent.post('/device/deactivate', json={'password': 'long-device-password-2026'}).status_code == 200
    assert agent.get('/device/me').status_code == 401
