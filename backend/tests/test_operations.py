from datetime import datetime, timedelta, timezone
import csv
import io
import uuid
from psycopg.types.json import Jsonb
from app.db import scope
from app.operations import scan_workspace
from test_administration import tenant
from test_integration import platform
from test_fleet import inventory, activated
from test_routes import STOP_A, STOP_B, ROUTE


def test_device_health_transitions_only_for_open_trip(tenant):
    client, code, _ = tenant
    bus, driver, device = inventory(client)
    agent, _ = activated(client, code, bus, driver, device)
    assert scan_workspace(code) == 0
    one = client.post('/stops', json=STOP_A).json()['id']
    two = client.post('/stops', json=STOP_B).json()['id']
    route = client.post('/routes', json=ROUTE).json()
    assert client.put(f"/routes/{route['id']}/directions/up/stops", json={'stop_ids': [one, two]}).status_code == 200
    assert client.put('/fleet/buses/'+bus+'/route',json={'route_id':route['id']}).status_code == 200
    trip_id = str(uuid.uuid4())
    body = {'id': trip_id, 'route_id': route['id'], 'route_version_id': route['version_id'],
            'direction': 'up', 'started_at': (datetime.now(timezone.utc)-timedelta(minutes=3)).isoformat()}
    assert agent.put('/device/trips/'+trip_id, json=body).status_code == 200
    assert agent.post('/device/heartbeat', json={'gps_enabled': True, 'app_version': 'test'}).status_code == 200
    assert scan_workspace(code) == 0
    with scope(code) as conn:
        conn.execute("INSERT INTO settings(key,value) VALUES('smtp',%s)", (Jsonb({'host':'smtp.example.invalid'}),))
    assert client.put('/notifications/preferences', json={'email_notifications': True, 'trip_alerts': False, 'device_alerts': True}).status_code == 200
    with scope(code) as conn:
        conn.execute("UPDATE devices SET last_seen_at=now()-interval '3 minutes' WHERE id=%s", (device,))
    assert scan_workspace(code) == 1
    assert scan_workspace(code) == 0
    with scope(code) as conn:
        assert [r['purpose'] for r in conn.execute("SELECT purpose FROM mail_outbox WHERE purpose LIKE 'device_%' ORDER BY created_at").fetchall()] == ['device_offline']
    events = client.get('/notifications/events').json()
    assert [row['kind'] for row in events] == ['offline']
    assert events[0]['bus_registration'] == 'GJ12AB1234'
    assert agent.post('/device/heartbeat', json={'gps_enabled': True, 'app_version': 'test'}).status_code == 200
    assert scan_workspace(code) == 1
    with scope(code) as conn:
        assert {r['purpose'] for r in conn.execute("SELECT purpose FROM mail_outbox WHERE purpose LIKE 'device_%'").fetchall()} == {'device_offline','device_recovered'}
    assert [row['kind'] for row in client.get('/notifications/events').json()] == ['recovered', 'offline']
    report = client.get('/reports/device-events').json()
    assert [row['kind'] for row in report] == ['recovered', 'offline']
    exported = client.get('/reports/device-events.csv')
    assert exported.status_code == 200
    assert len(list(csv.DictReader(io.StringIO(exported.text)))) == 2
    assert agent.put('/device/trips/'+trip_id, json={**body, 'ended_at': datetime.now(timezone.utc).isoformat()}).status_code == 200
    assert scan_workspace(code) == 0
