from datetime import date,timedelta,datetime,timezone
import csv,io
from concurrent.futures import ThreadPoolExecutor
import uuid
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app.main import app
from app.db import scope,master
from app.jobs import provision
from test_integration import platform
from test_administration import tenant,sign_in

BUS={'name':'City bus','registration':'GJ 12 AB 1234','capacity':40,'status':'active'}
DRIVER={'name':'Test driver','phone':'+91 9999999999','licence_number':'GJ-DL-123','licence_expires_on':(date.today()+timedelta(days=365)).isoformat(),'active':True}
DEVICE={'name':'Bus phone','serial_number':'phone-001','active':True}

def test_auto_serial_reuses_deleted_number_without_reusing_device_identity(tenant):
    client,code,_=tenant
    def create():
        response=client.post('/fleet/devices',json={'name':'Test device','platform':'android'})
        assert response.status_code==201,response.text
        return response.json()
    first,second=create(),create()
    assert first['serial_number'].isdigit() and 8 <= len(first['serial_number']) <= 12
    assert second['serial_number'].isdigit() and 8 <= len(second['serial_number']) <= 12
    assert first['serial_number'] != second['serial_number']
    assert client.post('/fleet/bulk-delete',json={'kind':'devices','ids':[second['id']]}).status_code==200
    replacement=create()
    assert replacement['serial_number']==second['serial_number'] and replacement['id']!=second['id']
    assert {row['id'] for row in client.get('/fleet/devices/history').json()}=={second['id']}
    with scope(code) as conn:
        assert conn.execute('SELECT serial_number FROM devices WHERE id=%s',(second['id'],)).fetchone()['serial_number']==second['serial_number']

def test_android_pairs_with_one_short_otp_and_rejects_replay(tenant):
    c,code,_=tenant
    bus=c.post('/fleet/buses',json=BUS).json()['id']
    device=c.post('/fleet/devices',json={'name':'OTP phone','platform':'android'}).json()['id']
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device}).status_code==200
    issued=c.post('/fleet/devices/'+device+'/activation')
    assert issued.status_code==200,issued.text
    otp=issued.json()['activation_code']
    assert otp.isdigit() and len(otp)==8
    app_client=TestClient(app)
    assert app_client.post('/device/activate-otp',json={'otp':'00000000'}).status_code==401
    activated=app_client.post('/device/activate-otp',json={'otp':otp})
    assert activated.status_code==200,activated.text
    assert activated.json()['device_id']==device
    assert app_client.post('/device/activate-otp',json={'otp':otp}).status_code==401

def test_iphone_test_provision_creates_assignment_and_one_time_key(tenant):
    c,code,_=tenant
    bus=c.post('/fleet/buses',json=BUS)
    assert bus.status_code==201,bus.text
    provisioned=c.post('/fleet/iphone-test/provision',json={'bus_id':bus.json()['id'],'name':'Pilot iPhone'})
    assert provisioned.status_code==201,provisioned.text
    result=provisioned.json()
    assert result['workspace']==code and result['device_id'] and result['activation_code']
    device=next(row for row in c.get('/fleet/devices').json() if row['id']==result['device_id'])
    assert device['platform']=='iphone_web' and device['bus_id']==bus.json()['id']
    assert c.post('/fleet/iphone-test/provision',json={'bus_id':bus.json()['id'],'name':'Duplicate iPhone'}).status_code==409
    separate=c.post('/fleet/iphone-test/provision',json={'create_test_bus':True,'name':'Second pilot iPhone'})
    assert separate.status_code==201,separate.text
    assert separate.json()['bus_registration'].startswith('IPHTEST')
    assert c.post('/fleet/iphone-test/provision',json={'name':'Missing bus'}).status_code==422
    pilot=TestClient(app)
    activated=pilot.post('/device/activate',json={**{k:result[k] for k in ('workspace','device_id','activation_code')},'platform':'iphone_web'})
    assert activated.status_code==200,activated.text
    pilot.headers['Authorization']='Bearer '+activated.json()['access_token']
    assert pilot.get('/device/me').json()['platform']=='iphone_web'

def inventory(c):
    ids=[]
    for kind,body in [('buses',BUS),('drivers',DRIVER),('devices',DEVICE)]:
        r=c.post('/fleet/'+kind,json=body);assert r.status_code==201,r.text;ids.append(r.json()['id'])
    return ids

def test_bus_analytics_tracks_setup(tenant):
    c,_,_=tenant
    empty=c.get('/fleet/buses/analytics')
    assert empty.status_code==200,empty.text
    assert empty.json()['total']==0
    bus,driver,device=inventory(c)
    pending=c.get('/fleet/buses/analytics').json()
    assert pending['total']==1 and pending['active']==1 and pending['needs_setup']==1
    assert pending['with_driver']==0 and pending['with_device']==0 and pending['ready']==0
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':device}).status_code==200
    assigned=c.get('/fleet/buses/analytics').json()
    assert assigned['with_driver']==1 and assigned['with_device']==1 and assigned['needs_setup']==1
    dashboard=c.get('/dashboard').json()
    assert dashboard['counts']['buses']==1 and dashboard['counts']['devices']==1
    assert dashboard['insights']['needs_setup']==1 and dashboard['insights']['ready_buses']==0
    assert dashboard['insights']['active_trips']==0
    resources=c.get('/fleet/resources/analytics').json()
    assert resources['drivers']['total']==1 and resources['drivers']['assigned']==1
    assert resources['devices']['total']==1 and resources['devices']['assigned']==1

def test_bulk_delete_unused_records_is_atomic_and_preserves_history(tenant):
    c,code,_=tenant
    first=c.post('/fleet/devices',json={'name':'Unused one','serial_number':'UNUSED-ONE','platform':'linux'}).json()['id']
    second=c.post('/fleet/devices',json={'name':'Unused two','serial_number':'UNUSED-TWO','platform':'linux'}).json()['id']
    bus,driver,used=inventory(c)
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':used}).status_code==200
    agent,_=activated(c,code,bus,driver,used)
    rejected=c.post('/fleet/bulk-delete',json={'kind':'devices','ids':[first,str(uuid.uuid4())]})
    assert rejected.status_code==404,rejected.text
    assert {item['id'] for item in c.get('/fleet/devices').json()}=={first,second,used}
    deleted=c.post('/fleet/bulk-delete',json={'kind':'devices','ids':[first,used]})
    assert deleted.status_code==200 and deleted.json()=={'deleted':2,'unassigned_buses':1}
    assert [item['id'] for item in c.get('/fleet/devices').json()]==[second]
    removed=c.get('/fleet/devices/history').json()
    assert {item['id'] for item in removed}=={first,used}
    assert all(item['deleted_at'] for item in removed)
    assigned=next(row for row in c.get('/fleet/buses').json() if row['id']==bus)
    assert assigned['device_id'] is None and assigned['driver_id']==driver
    history=c.get('/fleet/buses/'+bus+'/history').json()
    assert history[0]['device_name'] is None and history[1]['device_name']==DEVICE['name'] and history[1]['ended_at']
    with scope(code) as conn:
        assignments=conn.execute('SELECT device_id,ended_at FROM bus_assignments WHERE bus_id=%s ORDER BY started_at DESC,id',(bus,)).fetchall()
        assert assignments[0]['device_id'] is None and assignments[1]['device_id']==uuid.UUID(used)
    assert agent.get('/device/me').status_code==401
    assert c.get('/fleet/summary').json()['devices']==1
    with scope(code) as conn:
        archived=conn.execute('SELECT active,deleted_at,serial_number FROM devices WHERE id=%s',(used,)).fetchone()
        assert not archived['active'] and archived['deleted_at'] and archived['serial_number']=='PHONE-001'
    replacement=c.post('/fleet/devices',json=DEVICE)
    assert replacement.status_code==201,replacement.text
    assert replacement.json()['id']!=used
    assert c.post('/fleet/bulk-delete',json={'kind':'devices','ids':[used]}).status_code==404
    assert c.post('/fleet/bulk-delete',json={'kind':'buses','ids':[bus]}).status_code==409
    assert c.post('/fleet/bulk-delete',json={'kind':'drivers','ids':[driver]}).status_code==409

def test_device_removal_waits_for_active_trip(tenant):
    from test_quick_setup import setup_body
    c,code,_=tenant
    setup=c.post('/quick-setup',json=setup_body('DELETE-TRIP')).json()
    agent=TestClient(app)
    activation=agent.post('/device/activate',json={
        'workspace':code,'device_id':setup['device_id'],
        'activation_code':setup['activation_code'],'platform':'android'})
    assert activation.status_code==200,activation.text
    agent.headers['Authorization']='Bearer '+activation.json()['access_token']
    route=c.get('/routes/'+setup['route_id']).json()
    trip_id=str(uuid.uuid4())
    body={'id':trip_id,'route_id':setup['route_id'],'route_version_id':route['version']['id'],
          'direction':'up','started_at':datetime.now(timezone.utc).isoformat()}
    assert agent.put('/device/trips/'+trip_id,json=body).status_code==200
    blocked=c.post('/fleet/bulk-delete',json={'kind':'devices','ids':[setup['device_id']]})
    assert blocked.status_code==409 and 'End the active trip' in blocked.text
    assert agent.get('/device/me').status_code==200
    assert next(row for row in c.get('/fleet/buses').json() if row['id']==setup['bus_id'])['device_id']==setup['device_id']

def test_linux_announcement_settings_and_remote_test(tenant):
    c,code,_=tenant
    bus,driver,_=inventory(c)
    linux=c.post('/fleet/devices',json={'name':'Linux audio device','serial_number':'LINUX-AUDIO-1','platform':'linux'}).json()['id']
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':linux}).status_code==200
    key=c.post('/fleet/devices/'+linux+'/activation').json()
    agent=TestClient(app)
    activation=agent.post('/device/activate',json={**{k:key[k] for k in ('workspace','device_id','activation_code')},'platform':'linux'})
    assert activation.status_code==200,activation.text
    agent.headers['Authorization']='Bearer '+activation.json()['access_token']
    assert c.put('/settings/announcements',json={'languages':['mr','gu']}).status_code==200
    assert agent.get('/device/announcement-settings').json()=={'languages':['mr','gu']}
    queued=c.post('/fleet/devices/'+linux+'/announcement-test')
    assert queued.status_code==200,queued.text
    command=agent.get('/device/commands').json()[0]
    assert command['id']==queued.json()['id']
    assert agent.post('/device/commands/'+command['id']+'/ack',json={'status':'done','result':'Playback completed'}).status_code==200
    assert c.get('/fleet/devices/'+linux+'/announcement-test/latest').json()['status']=='done'
    assert agent.get('/device/commands').json()==[]

def activated(c,code,bus,driver,device):
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':device}).status_code==200
    code_response=c.post('/fleet/devices/'+device+'/activation')
    assert code_response.status_code==200,code_response.text
    activation=code_response.json()
    agent=TestClient(app)
    r=agent.post('/device/activate',json={k:activation[k] for k in ('workspace','device_id','activation_code')})
    assert r.status_code==200,r.text
    agent.headers['Authorization']='Bearer '+r.json()['access_token']
    return agent,activation

def test_android_remote_announcement_test(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    assert agent.get('/device/announcement-settings').json()['languages']==['en','hi','mr','gu']
    queued=c.post('/fleet/devices/'+device+'/announcement-test')
    assert queued.status_code==200,queued.text
    command=agent.get('/device/commands').json()[0]
    assert command['id']==queued.json()['id']
    assert agent.post('/device/commands/'+command['id']+'/ack',json={'status':'failed','result':'Offline voice not installed'}).status_code==200
    assert c.get('/fleet/devices/'+device+'/announcement-test/latest').json()['status']=='failed'

def test_linux_device_location_ingestion(tenant):
    c,code,_=tenant
    bus=c.post('/fleet/buses',json=BUS).json()['id']
    device=c.post('/fleet/devices',json={'name':'Linux box','serial_number':'linux-001','platform':'linux'}).json()['id']
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device}).status_code==200
    activation=c.post('/fleet/devices/'+device+'/activation').json()
    agent=TestClient(app)
    data={k:activation[k] for k in ('workspace','device_id','activation_code')}
    assert agent.post('/device/activate',json={**data,'platform':'android'}).status_code==401
    r=agent.post('/device/activate',json={**data,'platform':'linux'})
    assert r.status_code==200,r.text
    agent.headers['Authorization']='Bearer '+r.json()['access_token']
    assert agent.get('/device/me').json()['platform']=='linux'
    event={'id':str(uuid.uuid4()),'sequence':1,'recorded_at':datetime.now(timezone.utc).isoformat(),
           'latitude':23.0225,'longitude':72.5714,'accuracy_m':8,'speed_mps':7}
    assert agent.post('/device/locations',json={'events':[event]}).json()['accepted']==1
    assert agent.post('/device/locations',json={'events':[event]}).json()['duplicates']==1
    assert agent.post('/device/locations',json={'events':[{**event,'latitude':91}]}).status_code==422
    latest=c.get('/fleet/locations').json()
    assert latest[0]['platform']=='linux' and float(latest[0]['latitude'])==23.0225

def test_tracking_socket_snapshot_and_company_scope(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    with c.websocket_connect('/ws/tracking?workspace='+code,headers={'origin':'http://localhost:3000'}) as socket:
        first=socket.receive_json()
        assert first['type']=='snapshot' and first['locations'][0]['device_id']==device
        event={'id':str(uuid.uuid4()),'sequence':1,'recorded_at':datetime.now(timezone.utc).isoformat(),
               'latitude':23.0225,'longitude':72.5714,'accuracy_m':8,'speed_mps':7}
        assert agent.post('/device/locations',json={'events':[event]}).status_code==200
        update=socket.receive_json()
        assert update['type']=='location' and update['location']['device_id']==device
        assert float(update['location']['latitude'])==23.0225
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect('/ws/tracking?workspace=other-company',headers={'origin':'http://localhost:3000'}) as socket:
            socket.receive_json()
    with pytest.raises(WebSocketDisconnect):
        with c.websocket_connect('/ws/tracking?workspace='+code,headers={'origin':'https://untrusted.example'}) as socket:
            socket.receive_json()
    with pytest.raises(WebSocketDisconnect):
        with TestClient(app).websocket_connect('/ws/tracking?workspace='+code,headers={'origin':'http://localhost:3000'}) as socket:
            socket.receive_json()

def test_gps_history_report_csv_and_permissions(tenant):
    c,code,_=tenant;bus,driver,device=inventory(c);agent,_=activated(c,code,bus,driver,device)
    event={'id':str(uuid.uuid4()),'sequence':1,'recorded_at':datetime.now(timezone.utc).isoformat(),
           'latitude':23.0225,'longitude':72.5714,'accuracy_m':8,'speed_mps':7}
    assert agent.post('/device/locations',json={'events':[event]}).status_code==200
    with scope(code) as conn:conn.execute('UPDATE devices SET name=%s WHERE id=%s',('=2+2',device))
    rows=c.get('/reports/gps').json()
    assert len(rows)==1 and rows[0]['id']==event['id'] and rows[0]['bus_registration']=='GJ12AB1234'
    response=c.get('/reports/gps.csv');assert response.status_code==200,response.text
    csv_rows=list(csv.DictReader(io.StringIO(response.text)))
    assert csv_rows[0]['device_name']=="'=2+2"
    assert c.get('/reports/gps?workspace=other-company').status_code==403
    assert c.get('/reports/gps?from_at=2026-01-01T00:00:00Z&to_at=2026-03-01T00:00:00Z').status_code==422
    role=next(r for r in c.get('/roles').json() if r['name']=='Viewer')
    c.post('/users',json={'name':'Report viewer','email':'reportviewer@example.com','role_id':role['id'],'password':'Testing-password-12345'})
    viewer=sign_in(code,'reportviewer@example.com')
    assert viewer.get('/reports/gps').status_code==200
    assert viewer.get('/reports/gps.csv').status_code==403

def test_fleet_crud_uniqueness_and_history(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    assert c.get('/fleet/buses').json()[0]['registration']=='GJ12AB1234'
    assert c.post('/fleet/buses',json={**BUS,'registration':'GJ-12-AB-1234'}).status_code==409
    assert c.put('/fleet/buses/'+bus,json={**BUS,'capacity':0}).status_code==422
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':device}).status_code==200
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver,'device_id':device}).status_code==200
    assert len(c.get('/fleet/buses/'+bus+'/history').json())==1
    assert c.put('/fleet/buses/'+bus,json={**BUS,'status':'maintenance'}).status_code==409
    assert c.put('/fleet/drivers/'+driver,json={**DRIVER,'active':False}).status_code==409
    assert c.put('/fleet/devices/'+device,json={**DEVICE,'active':False}).status_code==409
    assert c.put('/fleet/buses/'+bus+'/assignment',json={}).status_code==200
    assert c.get('/fleet/buses/'+bus+'/history').json()[0]['ended_at']
    assert c.put('/fleet/buses/'+bus,json={**BUS,'status':'maintenance'}).status_code==200
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver}).status_code==409
    assert c.get('/fleet/summary').json()['buses']==1

def test_assignment_conflict_rollback_and_concurrency(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    second=c.post('/fleet/buses',json={**BUS,'registration':'GJ01CD1234'}).json()['id']
    other=sign_in(code,'owner@example.com')
    def assign(client,id):return client.put('/fleet/buses/'+id+'/assignment',json={'driver_id':driver,'device_id':device}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=[pool.submit(assign,c,bus),pool.submit(assign,other,second)]
        assert sorted(f.result(timeout=10) for f in results)==[200,409]
    with scope(code) as conn: assert conn.execute('SELECT count(*) AS n FROM bus_assignments WHERE ended_at IS NULL').fetchone()['n']==1
    winner=next(row for row in c.get('/fleet/buses').json() if row['device_id'])
    assert c.put('/fleet/buses/'+winner['id']+'/assignment',json={'driver_id':str(uuid.uuid4())}).status_code==404
    assert next(row for row in c.get('/fleet/buses').json() if row['id']==winner['id'])['device_id']==device

def test_expired_driver_and_disabled_device(tenant):
    c,_,_=tenant
    bus,driver,device=inventory(c)
    assert c.put('/fleet/drivers/'+driver,json={**DRIVER,'licence_expires_on':(date.today()-timedelta(days=1)).isoformat()}).status_code==200
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'driver_id':driver}).status_code==409
    assert c.put('/fleet/devices/'+device,json={**DEVICE,'active':False}).status_code==200
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device}).status_code==409

def test_activation_heartbeat_redaction_and_revoke(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,activation=activated(c,code,bus,driver,device)
    assert agent.get('/device/me').json()['bus_id']==bus
    assert agent.get('/fleet/buses').status_code==401
    assert agent.post('/device/activate',json={k:activation[k] for k in ('workspace','device_id','activation_code')}).status_code==401
    assert agent.post('/device/heartbeat',json={'battery_percent':101,'gps_enabled':True,'app_version':'0.1'}).status_code==422
    assert agent.post('/device/heartbeat',json={'battery_percent':82,'gps_enabled':True,'app_version':'0.1'}).status_code==200
    row=c.get('/fleet/devices').json()[0]
    assert row['connection_status']=='online' and row['battery_percent']==82
    assert not any(k in row for k in ('token_hash','activation_hash','activation_code'))
    with scope(code) as conn:
        row=conn.execute('SELECT token_hash,activation_hash FROM devices WHERE id=%s',(device,)).fetchone()
        assert row['token_hash'] not in agent.headers['Authorization'] and row['activation_hash'] is None
    assert c.post('/fleet/devices/'+device+'/revoke').status_code==200
    assert agent.get('/device/me').status_code==401

def test_activation_attempt_expiry_and_wrong_workspace(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    assert c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device}).status_code==200
    issued=c.post('/fleet/devices/'+device+'/activation').json()
    body={k:issued[k] for k in ('workspace','device_id','activation_code')}
    agent=TestClient(app)
    assert agent.post('/device/activate',json={**body,'workspace':'platform'}).status_code==401
    for _ in range(5): assert agent.post('/device/activate',json={**body,'activation_code':'wrong'}).status_code==401
    assert agent.post('/device/activate',json=body).status_code==401
    issued=c.post('/fleet/devices/'+device+'/activation').json()
    with scope(code) as conn:conn.execute("UPDATE devices SET activation_expires_at=now()-interval '1 second' WHERE id=%s",(device,))
    assert agent.post('/device/activate',json={k:issued[k] for k in body}).status_code==401

def test_reassignment_invalidates_old_token(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    second=c.post('/fleet/buses',json={**BUS,'registration':'GJ01CD1234'}).json()['id']
    assert c.put('/fleet/buses/'+bus+'/assignment',json={}).status_code==200
    assert agent.get('/device/me').status_code==401
    assert c.put('/fleet/buses/'+second+'/assignment',json={'device_id':device}).status_code==200
    assert agent.get('/device/me').status_code==401

def test_company_isolation_and_viewer(tenant,platform):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    othercode='other-'+uuid.uuid4().hex[:8]
    r=platform.post('/clients',json={'code':othercode,'name':'Other company','admin_email':'owner@example.com'})
    provision(r.json()['id'])
    assert c.get('/fleet/buses?workspace='+othercode).status_code==403
    assert platform.get('/fleet/buses').status_code==422
    assert platform.get('/fleet/buses?workspace='+othercode).json()==[]
    assert platform.put('/fleet/buses/'+bus+'?workspace='+othercode,json=BUS).status_code==404
    assert platform.put('/fleet/buses/'+bus+'/assignment?workspace='+othercode,json={'device_id':device}).status_code==404
    assert platform.post('/fleet/devices/'+device+'/revoke?workspace='+othercode).status_code==404
    role=next(r for r in c.get('/roles').json() if r['name']=='Viewer')
    c.post('/users',json={'name':'Viewer','email':'viewer@example.com','role_id':role['id'],'password':'Testing-password-12345'})
    viewer=sign_in(code,'viewer@example.com')
    assert viewer.get('/fleet/buses').status_code==200
    assert viewer.post('/fleet/buses',json=BUS).status_code==403
    assert viewer.post('/fleet/devices/'+device+'/activation').status_code==403

def test_suspension_and_licence_block_devices(tenant,platform):
    c,code,id=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    assert platform.patch('/clients/'+id+'/status',json={'status':'suspended'}).status_code==200
    assert agent.get('/device/me').status_code==401
    assert platform.patch('/clients/'+id+'/status',json={'status':'active'}).status_code==200
    assert agent.get('/device/me').status_code==401
    c=sign_in(code,'owner@example.com')
    agent,_=activated(c,code,bus,driver,device)
    assert platform.put('/clients/'+id+'/licence',json={'plan':'Expired','max_users':25,'expires_at':(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()}).status_code==200
    assert agent.get('/device/me').status_code==401

def test_fleet_migration_and_tenant_only_tables(tenant):
    from app.migrations import migrate
    c,code,_=tenant
    inventory(c)
    with scope(code) as conn:
        migrate(conn)
        assert conn.execute('SELECT count(*) AS n FROM buses').fetchone()['n']==1
        assert conn.execute('SELECT 1 FROM schema_version WHERE version=3').fetchone()
    with master() as conn: assert conn.execute("SELECT to_regclass('buses') AS table_name").fetchone()['table_name'] is None

def test_search_and_cross_company_all_resources(tenant,platform):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    for kind in ('buses','drivers','devices'):
        assert c.get('/fleet/'+kind+'?q=no-match').json()==[]
        assert c.get('/fleet/'+kind+'?limit=0').status_code==422
        assert c.get('/fleet/'+kind+'?offset=1').json()==[]
    assert c.get('/fleet/drivers?q=Test').json()[0]['id']==driver
    assert c.get('/fleet/devices?q=PHONE').json()[0]['id']==device
    othercode='other-'+uuid.uuid4().hex[:8]
    r=platform.post('/clients',json={'code':othercode,'name':'Other company','admin_email':'owner@example.com'});provision(r.json()['id'])
    assert platform.put('/fleet/drivers/'+driver+'?workspace='+othercode,json=DRIVER).status_code==404
    assert platform.put('/fleet/devices/'+device+'?workspace='+othercode,json=DEVICE).status_code==404
    assert platform.get('/fleet/buses/'+bus+'/history?workspace='+othercode).status_code==404
    assert platform.get('/fleet/buses?workspace=unknown-company').status_code==409
    assert platform.get('/auth/me').status_code==200

def test_activation_concurrency_and_expired_token(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device})
    issued=c.post('/fleet/devices/'+device+'/activation').json()
    data={k:issued[k] for k in ('workspace','device_id','activation_code')}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=[pool.submit(lambda:TestClient(app).post('/device/activate',json=data)) for _ in range(2)]
        responses=[f.result(timeout=10) for f in results]
    assert sorted(r.status_code for r in responses)==[200,401]
    token=next(r for r in responses if r.status_code==200).json()['access_token']
    with scope(code) as conn:assert conn.execute('SELECT token_expires_at FROM devices WHERE id=%s',(device,)).fetchone()['token_expires_at'] is None
    assert TestClient(app).get('/device/me',headers={'Authorization':'Bearer '+token}).status_code==200
    with scope(code) as conn:conn.execute("UPDATE devices SET token_expires_at=now()-interval '1 second' WHERE id=%s",(device,))
    assert TestClient(app).get('/device/me',headers={'Authorization':'Bearer '+token}).status_code==401

def test_valid_legacy_device_credential_is_migrated_without_repairing(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    c.put('/fleet/buses/'+bus+'/assignment',json={'device_id':device})
    issued=c.post('/fleet/devices/'+device+'/activation').json()
    response=TestClient(app).post('/device/activate',json={k:issued[k] for k in ('workspace','device_id','activation_code')})
    assert response.status_code==200,response.text
    token=response.json()['access_token']
    with scope(code) as conn:conn.execute("UPDATE devices SET token_expires_at=now()+interval '2 days' WHERE id=%s",(device,))
    agent=TestClient(app)
    agent.headers['Authorization']='Bearer '+token
    assert agent.get('/device/me').status_code==200
    with scope(code) as conn:assert conn.execute('SELECT token_expires_at FROM devices WHERE id=%s',(device,)).fetchone()['token_expires_at'] is None
    assert c.post('/fleet/devices/'+device+'/revoke').status_code==200
    assert agent.get('/device/me').status_code==401

def test_v2_to_v3_upgrade_preserves_identity_and_settings(tenant):
    from app.migrations import migrate
    from psycopg.types.json import Jsonb
    _,code,_=tenant
    with scope(code) as conn:
        conn.execute('DROP TABLE announcement_events')
        conn.execute('DROP TABLE device_events,device_alert_state,device_commands')
        conn.execute('DROP TABLE device_locations,device_trips,bus_assignments,devices,drivers,buses')
        conn.execute('DELETE FROM schema_version WHERE version IN (3,6,7,9,11,12,14,17)')
        conn.execute("INSERT INTO settings VALUES('upgrade-marker',%s)",(Jsonb({'preserved':True}),))
        migrate(conn)
        assert conn.execute("SELECT value FROM settings WHERE key='upgrade-marker'").fetchone()['value']=={'preserved':True}
        assert conn.execute('SELECT count(*) AS n FROM users').fetchone()['n']==1
        assert conn.execute('SELECT count(*) AS n FROM buses').fetchone()['n']==0
        assert conn.execute('SELECT 1 FROM schema_version WHERE version=3').fetchone()

def test_device_health_ages_to_offline(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    assert agent.post('/device/heartbeat',json={'battery_percent':70,'gps_enabled':False,'app_version':'test'}).status_code==200
    assert c.get('/fleet/summary').json()['online_devices']==1
    with scope(code) as conn:conn.execute("UPDATE devices SET last_seen_at=now()-interval '91 seconds' WHERE id=%s",(device,))
    assert c.get('/fleet/devices').json()[0]['connection_status']=='offline'
    assert c.get('/fleet/summary').json()['online_devices']==0
