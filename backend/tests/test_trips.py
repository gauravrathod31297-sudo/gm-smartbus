from datetime import datetime,timezone,timedelta
import uuid
import csv,io
from psycopg.types.json import Jsonb
from fastapi.testclient import TestClient
from app.main import app
from app.db import scope,master
from test_integration import platform
from test_administration import tenant
from test_fleet import BUS,DEVICE,activated,inventory
from test_routes import STOP_A,STOP_B,ROUTE

def test_auto_reverse_return_trip_announces_return_stops(tenant):
    client,code,_=tenant
    bus,driver,device=inventory(client)
    agent,_=activated(client,code,bus,driver,device)
    first=client.post('/stops',json=STOP_A).json()['id']
    last=client.post('/stops',json=STOP_B).json()['id']
    route=client.post('/routes',json=ROUTE).json()
    assert client.put(f"/routes/{route['id']}/directions/up/stops",json={'stop_ids':[first,last]}).status_code==200
    assert client.put('/fleet/buses/'+bus+'/route',json={'route_id':route['id']}).status_code==200
    manifest=agent.get('/device/routes/'+route['id']).json()
    assert manifest['down_auto'] and [stop['id'] for stop in manifest['down']]==[last,first]
    assert [stop['sequence'] for stop in manifest['down']]==[1,2]
    candidates=agent.get('/device/route-candidates')
    assert candidates.status_code==200
    selected=next(item for item in candidates.json() if item['id']==route['id'])
    assert [stop['id'] for stop in selected['up']]==[first,last]
    assert [stop['id'] for stop in selected['down']]==[last,first]
    assert {stop['id'] for stop in client.get('/fleet/map-stops').json()}=={first,last}
    assert client.get('/fleet/map-stops?workspace=another-company').status_code==403
    trip_id=str(uuid.uuid4())
    body={'id':trip_id,'route_id':route['id'],'route_version_id':route['version_id'],
          'direction':'down','started_at':datetime.now(timezone.utc).isoformat()}
    assert agent.put('/device/trips/'+trip_id,json=body).status_code==200
    assert next(row for row in client.get('/fleet/buses').json() if row['id']==bus)['route_id']==route['id']
    active=agent.get('/device/trips/active').json()
    assert [stop['id'] for stop in active['stops']]==[last,first]
    live=client.get('/fleet/live-routes').json()
    assert [stop['id'] for stop in live[0]['stops']]==[last,first]
    event={'trip_id':trip_id,'stop_id':first,'status':'queued','languages':['hi','mr'],
           'eta_seconds':15,'occurred_at':datetime.now(timezone.utc).isoformat()}
    assert agent.put('/device/announcements/'+str(uuid.uuid4()),json=event).status_code==200
    assert client.get('/reports/announcements').json()[0]['stop_name']==STOP_A['name']

def test_trip_sync_gps_and_report(tenant):
    c,code,_=tenant
    bus,driver,device=inventory(c)
    agent,_=activated(c,code,bus,driver,device)
    one=c.post('/stops',json=STOP_A).json()['id'];two=c.post('/stops',json=STOP_B).json()['id']
    route=c.post('/routes',json=ROUTE).json()
    assert c.put(f"/routes/{route['id']}/directions/up/stops",json={'stop_ids':[one,two]}).status_code==200
    assert c.put('/fleet/buses/'+bus+'/route',json={'route_id':route['id']}).status_code==200
    with scope(code) as conn:
        conn.execute("INSERT INTO settings(key,value) VALUES('smtp',%s)",(Jsonb({'host':'smtp.example.invalid'}),))
    assert c.put('/notifications/preferences',json={'email_notifications':True,'trip_alerts':True,'device_alerts':False}).status_code==200
    started=datetime.now(timezone.utc)-timedelta(minutes=1)
    trip_id=str(uuid.uuid4())
    body={'id':trip_id,'route_id':route['id'],'route_version_id':route['version_id'],
          'direction':'up','started_at':started.isoformat()}
    path='/device/trips/'+trip_id
    assert agent.put(path,json=body).status_code==200
    with scope(code) as conn:
        assert [row['purpose'] for row in conn.execute("SELECT purpose FROM mail_outbox WHERE purpose LIKE 'trip_%'").fetchall()]==['trip_started']
    live_routes=c.get('/fleet/live-routes')
    assert live_routes.status_code==200,live_routes.text
    assert len(live_routes.json())==1
    assert live_routes.json()[0]['device_id']==device
    assert [s['name'] for s in live_routes.json()[0]['stops']]==[STOP_A['name'],STOP_B['name']]
    assert c.get('/fleet/live-routes?workspace=another-company').status_code==403
    active=agent.get('/device/trips/active')
    assert active.status_code==200 and active.json()['trip']['id']==trip_id
    assert [stop['name'] for stop in active.json()['stops']]==[STOP_A['name'],STOP_B['name']]
    assert agent.put(path,json=body).status_code==200
    with scope(code) as conn:
        assert [row['purpose'] for row in conn.execute("SELECT purpose FROM mail_outbox WHERE purpose LIKE 'trip_%'").fetchall()]==['trip_started']
    assert agent.put('/device/trips/'+str(uuid.uuid4()),json=body).status_code==422
    assert agent.put(path,json={**body,'route_id':str(uuid.uuid4())}).status_code==409
    second=str(uuid.uuid4())
    assert agent.put('/device/trips/'+second,json={**body,'id':second}).status_code==409
    event={'id':str(uuid.uuid4()),'trip_id':trip_id,'sequence':1,'recorded_at':datetime.now(timezone.utc).isoformat(),
           'latitude':23.0225,'longitude':72.5714,'accuracy_m':8,'speed_mps':7}
    assert agent.post('/device/locations',json={'events':[event]}).json()['accepted']==1
    assert agent.get('/device/me').json()['last_sequence']==1
    assert agent.post('/device/locations',json={'events':[{**event,'id':str(uuid.uuid4()),'sequence':2,'trip_id':str(uuid.uuid4())}]}).status_code==422
    assert c.get('/reports/gps').json()[0]['trip_id']==trip_id
    assert c.get('/reports/trips').json()[0]['gps_points']==1
    announcement_id=str(uuid.uuid4())
    announcement={'trip_id':trip_id,'stop_id':two,'status':'queued','languages':['hi','mr'],
                  'eta_seconds':15,'occurred_at':datetime.now(timezone.utc).isoformat()}
    assert agent.put('/device/announcements/'+announcement_id,json={**announcement,'stop_id':str(uuid.uuid4())}).status_code==422
    assert agent.put('/device/announcements/'+announcement_id,json=announcement).status_code==200
    assert agent.put('/device/announcements/'+announcement_id,json=announcement).status_code==200
    played=agent.put('/device/announcements/'+announcement_id,json={**announcement,'status':'played'})
    assert played.status_code==200 and played.json()['status']=='played'
    assert agent.put('/device/announcements/'+str(uuid.uuid4()),json=announcement).status_code==409
    revisit={**announcement,'occurred_at':(datetime.now(timezone.utc)+timedelta(minutes=2)).isoformat()}
    assert agent.put('/device/announcements/'+str(uuid.uuid4()),json=revisit).status_code==200
    review=c.get('/reports/announcements').json()
    assert len(review)==2 and {row['stop_name'] for row in review}=={STOP_B['name']}
    assert any(row['status']=='played' for row in review)
    assert review[0]['gps_at'] is not None
    exported=c.get('/reports/trips.csv')
    assert exported.status_code==200
    assert list(csv.DictReader(io.StringIO(exported.text)))[0]['id']==trip_id
    assert c.get('/reports/trips?workspace=another-company').status_code==403
    ended=datetime.now(timezone.utc).isoformat()
    assert agent.put(path,json={**body,'ended_at':ended}).json()['status']=='ended'
    assert agent.get('/device/trips/active').json()=={'trip':None}
    with scope(code) as conn:
        assert {row['purpose'] for row in conn.execute("SELECT purpose FROM mail_outbox WHERE purpose LIKE 'trip_%'").fetchall()}=={'trip_started','trip_ended'}
    waiting=c.get('/fleet/live-routes').json()
    assert len(waiting)==1 and waiting[0]['trip_id'] is None and waiting[0]['direction']=='auto'
    assert [stop['name'] for stop in waiting[0]['stops']]==[STOP_A['name'],STOP_B['name']]
    assert agent.put(path,json={**body,'ended_at':ended}).json()['status']=='ended'
    assert agent.put('/device/trips/'+second,json={**body,'id':second,'ended_at':ended}).status_code==200
    with scope(code) as conn: assert conn.execute('SELECT count(*) AS n FROM device_trips').fetchone()['n']==2
    with master() as conn: assert conn.execute("SELECT to_regclass('device_trips') AS t").fetchone()['t'] is None

def test_stale_trip_requires_revoked_device_and_admin_reason(tenant):
    client,code,_=tenant
    bus,driver,device=inventory(client)
    agent,_=activated(client,code,bus,driver,device)
    one=client.post('/stops',json=STOP_A).json()['id'];two=client.post('/stops',json=STOP_B).json()['id']
    route=client.post('/routes',json=ROUTE).json()
    assert client.put(f"/routes/{route['id']}/directions/up/stops",json={'stop_ids':[one,two]}).status_code==200
    assert client.put('/fleet/buses/'+bus+'/route',json={'route_id':route['id']}).status_code==200
    trip_id=str(uuid.uuid4())
    started=(datetime.now(timezone.utc)-timedelta(minutes=20)).isoformat()
    body={'id':trip_id,'route_id':route['id'],'route_version_id':route['version_id'],'direction':'up','started_at':started}
    assert agent.put('/device/trips/'+trip_id,json=body).status_code==200
    path='/trips/'+trip_id+'/close-stale'
    assert client.post(path,json={'reason':'Abandoned test trip'}).status_code==409
    assert client.post('/fleet/devices/'+device+'/revoke').status_code==200
    listed=client.get('/reports/trips').json()[0]
    assert listed['device_offline'] and listed['can_close_stale']
    assert client.post(path,json={'reason':'short'}).status_code==422
    closed=client.post(path,json={'reason':'Abandoned test trip after device revocation'})
    assert closed.status_code==200,closed.text
    assert client.get('/reports/trips').json()[0]['ended_at'] is not None
    assert client.post(path,json={'reason':'Second closure attempt'}).status_code==409

def test_daily_trip_counts_use_india_days_and_stay_in_the_company(tenant):
    c,code,_=tenant
    bus,_,device=inventory(c)
    made=c.post('/routes',json=ROUTE).json(); route,version=made['id'],made['version_id']
    with scope(code) as conn:
        # 00:10 in India is still the day before in UTC.
        for direction in ('up','up','down'):
            conn.execute('''INSERT INTO device_trips(id,device_id,bus_id,route_id,route_version_id,direction,started_at,ended_at)
                SELECT %s,%s,%s,%s,%s,%s,t,t+interval '5 minutes'
                FROM (SELECT (date_trunc('day',now() AT TIME ZONE 'Asia/Kolkata')-interval '1 day'+interval '10 minutes') AT TIME ZONE 'Asia/Kolkata' AS t) x''',
                (uuid.uuid4(),device,bus,route,version,direction))
        yesterday=conn.execute("SELECT ((now() AT TIME ZONE 'Asia/Kolkata')::date-1)::text AS d").fetchone()['d']
    days=c.get('/reports/trips/daily?days=7').json()
    assert len(days)==7 and [d['day'] for d in days]==sorted(d['day'] for d in days)
    assert next(d for d in days if d['day']==yesterday)=={'day':yesterday,'up':2,'down':1}
    assert sum(d['up']+d['down'] for d in days)==3
    assert c.get('/reports/trips/daily?days=99').status_code==422
    assert c.get('/reports/trips/daily?workspace=another-company').status_code==403

def test_search_says_what_kind_of_record_it_found(tenant):
    c,_,_=tenant
    inventory(c)
    names={row['page']:row['detail'] for word in ('bus','driver','device') for row in c.get('/search?q='+word).json()}
    assert (names.get('Buses'),names.get('Drivers'),names.get('Devices'))==('Bus','Driver','Bus computer')
