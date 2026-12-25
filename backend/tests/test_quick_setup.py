from datetime import date, timedelta, datetime, timezone
import uuid
from app.db import scope
from test_administration import tenant
from test_integration import platform
from fastapi.testclient import TestClient
from app.main import app


def setup_body(suffix='A'):
    return {
        'bus': {'name': f'Bus {suffix}', 'registration': f'GJ01TEST{suffix}', 'capacity': 40},
        'driver': {'name': f'Driver {suffix}', 'phone': '+919000000000', 'licence_number': f'DLTEST{suffix}',
                   'licence_expires_on': (date.today() + timedelta(days=365)).isoformat()},
        'device': {'name': f'Tracker {suffix}', 'serial_number': f'TRACKER{suffix}', 'platform': 'android'},
        'route': {'name': f'Route {suffix}', 'code': f'ROUTE-{suffix}'},
        'stops': [{'name': 'First stop', 'latitude': 23.0225, 'longitude': 72.5714},
                  {'name': 'Last stop', 'latitude': 23.0300, 'longitude': 72.5800}],
    }


def test_complete_setup_is_atomic_and_connected(tenant):
    client, code, _ = tenant
    response = client.post('/quick-setup', json=setup_body())
    assert response.status_code == 201, response.text
    result = response.json()
    assert result['workspace'] == code and len(result['stop_ids']) == 2
    assert result['activation_code'].isdigit() and len(result['activation_code']) == 8
    route = client.get('/routes/' + result['route_id']).json()
    assert [s['id'] for s in route['up']] == result['stop_ids']
    assert [s['id'] for s in route['down']] == list(reversed(result['stop_ids']))
    assert route['down_auto']
    assert abs(float(route['version']['down_distance_m'])-float(route['version']['up_distance_m'])) < 0.01
    live = client.get('/fleet/live-routes').json()
    assert len(live) == 1 and live[0]['direction'] == 'auto'
    assert [stop['id'] for stop in live[0]['stops']] == result['stop_ids']
    bus = next(row for row in client.get('/fleet/buses').json() if row['id'] == result['bus_id'])
    assert client.put('/fleet/buses/'+result['bus_id'],json={
        'name':bus['name'],'registration':bus['registration'],'capacity':bus['capacity'],'status':bus['status']}).status_code == 200
    assert client.post('/fleet/buses',json={
        'name':'Another bus','registration':'GJ01OTHER','capacity':40,'route_id':result['route_id']}).status_code == 409
    with scope(code) as conn:
        assignment = conn.execute('SELECT * FROM bus_assignments WHERE bus_id=%s', (result['bus_id'],)).fetchone()
        assert str(assignment['driver_id']) == result['driver_id']
        assert str(assignment['device_id']) == result['device_id']
        assert str(conn.execute('SELECT route_id FROM buses WHERE id=%s',(result['bus_id'],)).fetchone()['route_id']) == result['route_id']
    duplicate = client.post('/quick-setup', json=setup_body())
    assert duplicate.status_code == 409, duplicate.text
    assert len(client.get('/fleet/buses').json()) == 1
    assert len(client.get('/stops').json()) == 2


def test_complete_setup_preserves_ten_decimal_stop_coordinates(tenant):
    client, _, _ = tenant
    body=setup_body('PRECISE')
    body['stops'][0]['latitude']=23.0225012345
    body['stops'][0]['longitude']=72.5714567890
    response=client.post('/quick-setup',json=body)
    assert response.status_code==201,response.text
    route=client.get('/routes/'+response.json()['route_id']).json()
    assert abs(float(route['up'][0]['latitude'])-23.0225012345)<1e-10
    assert abs(float(route['up'][0]['longitude'])-72.5714567890)<1e-10


def test_complete_setup_return_order_tracks_edits_but_keeps_custom_return(tenant):
    client, _, _ = tenant
    result = client.post('/quick-setup', json=setup_body('R')).json()
    route_id = result['route_id']
    first, last = result['stop_ids']
    third = client.post('/stops', json={'name':'Middle stop','latitude':23.026,'longitude':72.576}).json()['id']
    assert client.put(f'/routes/{route_id}/directions/up/stops',
                      json={'stop_ids':[first,third,last]}).status_code == 200
    detail = client.get('/routes/' + route_id).json()
    assert detail['down_auto']
    assert [stop['id'] for stop in detail['down']] == [last,third,first]
    # A legacy Quick Setup exact mirror becomes generated on the next UP edit.
    assert client.put(f'/routes/{route_id}/directions/down/stops',
                      json={'stop_ids':[last,third,first]}).status_code == 200
    assert client.put(f'/routes/{route_id}/directions/up/stops',
                      json={'stop_ids':[third,first,last]}).status_code == 200
    detail = client.get('/routes/' + route_id).json()
    assert detail['down_auto']
    assert [stop['id'] for stop in detail['down']] == [last,first,third]
    assert client.put(f'/routes/{route_id}/directions/down/stops',
                      json={'stop_ids':[last,third,first]}).status_code == 200
    assert client.put(f'/routes/{route_id}/directions/up/stops',
                      json={'stop_ids':[first,third,last]}).status_code == 200
    detail = client.get('/routes/' + route_id).json()
    assert not detail['down_auto']
    assert [stop['id'] for stop in detail['down']] == [last,third,first]


def test_paired_device_sees_only_its_bus_route(tenant):
    client, code, _ = tenant
    result = client.post('/quick-setup', json=setup_body('C')).json()
    other = client.post('/routes', json={'name':'Other bus route','code':'OTHER-C'}).json()['id']
    device = TestClient(app)
    activated = device.post('/device/activate',json={
        'workspace':code,'device_id':result['device_id'],
        'activation_code':result['activation_code'],'platform':'android'})
    assert activated.status_code == 200, activated.text
    device.headers['Authorization']='Bearer '+activated.json()['access_token']
    assert [route['id'] for route in device.get('/device/route-candidates').json()] == [result['route_id']]
    assigned_manifest=device.get('/device/routes/'+result['route_id']).json()
    assert [stop['id'] for stop in assigned_manifest['up']] == result['stop_ids']
    assert [stop['sequence'] for stop in assigned_manifest['up']] == [1,2]
    assert device.get('/device/routes/'+other).status_code == 404
    other_bus=client.post('/fleet/buses',json={'name':'Unassigned route bus','registration':'GJ01FREE','capacity':40}).json()['id']
    other_device=client.post('/fleet/devices',json={'name':'Unassigned tracker','serial_number':'FREE-C','platform':'linux'}).json()['id']
    assert client.put('/fleet/buses/'+other_bus+'/assignment',json={'device_id':other_device}).status_code == 200
    key=client.post('/fleet/devices/'+other_device+'/activation').json()
    unassigned=TestClient(app)
    activated=unassigned.post('/device/activate',json={**{k:key[k] for k in ('workspace','device_id','activation_code')},'platform':'linux'})
    assert activated.status_code == 200, activated.text
    unassigned.headers['Authorization']='Bearer '+activated.json()['access_token']
    assert unassigned.get('/device/route-candidates').json() == []
    assert unassigned.get('/device/routes').json() == []
    assert unassigned.get('/device/routes/'+other).status_code == 404
    trip_id=str(uuid.uuid4())
    other_version=client.get('/routes/'+other).json()['version']['id']
    attempt={'id':trip_id,'route_id':other,'route_version_id':other_version,
             'direction':'up','started_at':datetime.now(timezone.utc).isoformat()}
    assert unassigned.put('/device/trips/'+trip_id,json=attempt).status_code == 409
    assert next(bus for bus in client.get('/fleet/buses').json() if bus['id']==other_bus)['route_id'] is None
    assert unassigned.get('/device/routes/'+result['route_id']).status_code == 404
    assert client.put('/fleet/buses/'+result['bus_id']+'/route',json={'route_id':other}).status_code == 200
    assert [route['id'] for route in device.get('/device/routes').json()] == [other]


def test_route_stop_bulk_delete_guard_and_select_many(tenant):
    client, _, _ = tenant
    result = client.post('/quick-setup', json=setup_body('B')).json()
    stop_ids = result['stop_ids']
    guard = client.post('/routes-and-stops/bulk-delete', json={'kind': 'stops', 'ids': stop_ids})
    assert guard.status_code == 409
    deleted_route = client.post('/routes-and-stops/bulk-delete', json={'kind': 'routes', 'ids': [result['route_id']]})
    assert deleted_route.status_code == 409
    assert client.put('/fleet/buses/'+result['bus_id']+'/route',json={'route_id':None}).status_code == 200
    deleted_route = client.post('/routes-and-stops/bulk-delete', json={'kind': 'routes', 'ids': [result['route_id']]})
    assert deleted_route.status_code == 200, deleted_route.text
    deleted_stops = client.post('/routes-and-stops/bulk-delete', json={'kind': 'stops', 'ids': stop_ids})
    assert deleted_stops.status_code == 200, deleted_stops.text
    assert client.get('/routes').json() == []
    assert client.get('/stops').json() == []
