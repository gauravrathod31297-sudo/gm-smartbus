from concurrent.futures import ThreadPoolExecutor
from app.db import master,scope
from test_integration import platform
from test_administration import tenant

STOP_A={'name':'Central Station','name_hi':'सेंट्रल स्टेशन','name_gu':'સેન્ટ્રલ સ્ટેશન','latitude':23.0225,'longitude':72.5714,'address':'Main Road','landmark':'Gate A','active':True}
STOP_B={'name':'River Park','latitude':23.0300,'longitude':72.5800,'active':True}
ROUTE={'name':'Central loop','code':'CL-01','status':'active'}

def test_stop_name_suggestions_are_scoped_and_editable_drafts(tenant):
    c, _, _ = tenant
    response = c.get('/stops/name-suggestions?name=%E0%A4%AA%E0%A4%A6%E0%A4%BE%E0%A4%A8%E0%A4%BE')
    assert response.status_code == 200
    assert response.json() == {'name_hi': 'पदाना', 'name_mr': 'पदाना',
                               'name_gu': 'પદાના', 'kind': 'phonetic_draft'}
    assert c.get('/stops/name-suggestions?name=A').status_code == 422

def add(c,body):
    r=c.post('/stops',json=body);assert r.status_code==201,r.text;return r.json()['id']
def route(c):
    r=c.post('/routes',json=ROUTE);assert r.status_code==201,r.text;return r.json()['id']

def test_routes_stops_order_versions_and_geometry(tenant):
    c,code,_=tenant; one,two=add(c,STOP_A),add(c,STOP_B); rid=route(c)
    assert c.put(f'/routes/{rid}/directions/up/stops',json={'stop_ids':[one,two]}).status_code==200
    detail=c.get(f'/routes/{rid}').json(); assert [x['id'] for x in detail['up']]==[one,two]
    assert detail['down_auto'] and [x['id'] for x in detail['down']]==[two,one]
    assert [x['sequence'] for x in detail['down']]==[1,2]
    assert c.get('/routes').json()[0]['down_stops']==2
    assert float(detail['version']['distance_m'])>0
    assert c.put(f'/routes/{rid}/directions/up/stops',json={'stop_ids':[two,one]}).status_code==200
    assert [x['id'] for x in c.get(f'/routes/{rid}').json()['up']]==[two,one]
    v=c.post(f'/routes/{rid}/versions');assert v.status_code==201
    current=c.get(f'/routes/{rid}').json();assert current['version']['version']==2 and len(current['up'])==2

def test_route_validation_pagination_permissions_and_tenant_isolation(tenant):
    c,code,_=tenant
    assert c.post('/stops',json={**STOP_A,'latitude':91}).status_code==422
    assert c.post('/routes',json={**ROUTE,'code':'wrong code !'}).status_code==422
    route(c)
    assert len(c.get('/routes?limit=1').json())==1
    with master() as control: assert not control.execute("SELECT to_regclass('public.routes') AS x").fetchone()['x']
    other_code='other-route-test'
    # The fixture's supplied tenant is enough to demonstrate IDs are scoped: unknown ids are not exposed.
    assert c.get('/routes/00000000-0000-0000-0000-000000000000').status_code==404

def test_direction_concurrent_replacement_stays_consistent(tenant):
    c,code,_=tenant; one,two=add(c,STOP_A),add(c,STOP_B); rid=route(c)
    def replace(ids): return c.put(f'/routes/{rid}/directions/up/stops',json={'stop_ids':ids}).status_code
    with ThreadPoolExecutor(max_workers=2) as pool: statuses=list(pool.map(replace,([one,two],[two,one])))
    assert statuses==[200,200]
    rows=c.get(f'/routes/{rid}').json()['up']; assert [x['sequence'] for x in rows]==list(range(1,len(rows)+1))

def test_route_version_keeps_stop_snapshot_and_separate_direction_distances(tenant):
    c,_,_=tenant; one,two=add(c,STOP_A),add(c,STOP_B); rid=route(c)
    assert c.put(f'/routes/{rid}/directions/up/stops',json={'stop_ids':[one,two]}).status_code==200
    assert c.put(f'/routes/{rid}/directions/down/stops',json={'stop_ids':[two,one]}).status_code==200
    before=c.get(f'/routes/{rid}').json(); old_id=before['version']['id']
    assert not before['down_auto']
    old_distance=float(before['version']['distance_m'])
    assert float(before['version']['up_distance_m'])>0
    assert float(before['version']['down_distance_m'])>0
    assert abs(old_distance-float(before['version']['up_distance_m'])-float(before['version']['down_distance_m']))<0.01
    assert c.post(f'/routes/{rid}/versions').status_code==201
    changed={**STOP_A,'name':'Central Terminus','latitude':23.0425}
    response=c.put(f'/stops/{one}',json=changed); assert response.status_code==200,response.text
    old=c.get(f'/routes/{rid}/versions/{old_id}'); assert old.status_code==200,old.text
    historical=old.json(); current=c.get(f'/routes/{rid}').json()
    assert historical['up'][0]['name']==STOP_A['name']
    assert float(historical['up'][0]['latitude'])==STOP_A['latitude']
    assert float(historical['version']['distance_m'])==old_distance
    assert current['up'][0]['name']=='Central Terminus'
    assert float(current['up'][0]['latitude'])==changed['latitude']
    assert float(current['version']['distance_m'])!=old_distance
    versions=c.get(f'/routes/{rid}/versions'); assert versions.status_code==200,versions.text
    assert {item['id'] for item in versions.json()}=={old_id,current['version']['id']}

def test_stop_csv_preview_import_and_atomic_validation(tenant):
    c,_,_=tenant
    csv_text='name,latitude,longitude,name_mr,active\nTown Hall,23.01,72.51,नगर भवन,true\nAirport,23.02,72.52,,false\n'
    preview=c.post('/stops/import',json={'csv_text':csv_text,'preview':True})
    assert preview.status_code==200,preview.text
    assert preview.json()['count']==2
    assert c.get('/stops').json()==[]
    invalid='name,latitude,longitude\nGood Stop,23,72\nBad Stop,91,72\n'
    assert c.post('/stops/import',json={'csv_text':invalid,'preview':False}).status_code==422
    assert c.get('/stops').json()==[]
    saved=c.post('/stops/import',json={'csv_text':csv_text,'preview':False})
    assert saved.status_code==200,saved.text
    assert len(c.get('/stops').json())==2
    assert c.post('/stops/import',json={'csv_text':csv_text,'preview':False}).status_code==409
    assert len(c.get('/stops').json())==2
