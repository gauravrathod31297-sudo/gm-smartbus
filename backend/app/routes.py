"""Tenant-scoped route versions, immutable stop snapshots and ordered directions."""
import csv, io, re, uuid
from contextlib import contextmanager
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError, field_validator
from psycopg import sql
from psycopg.errors import UniqueViolation
from .db import master, scope
from .security import principal, require, audit
from .administration import locked_actor
from .map_lookup import resolve_google_link, search_places
from .security import rate_limit
from .fleet import device_scope
from fastapi import Request
from fastapi.responses import FileResponse
from .announcement_audio import LANGUAGES, attach_audio, asset_metadata, audio_key

router=APIRouter()

@contextmanager
def route_scope(user,workspace,write=False):
    permission='routes.write' if write else 'routes.read'
    require(user,permission)
    if user['code']=='platform':
        require(user,'clients.write' if write else 'clients.read')
        if not workspace or workspace=='platform': raise HTTPException(422,'Select a company workspace')
        if write:
            with master() as control:
                locked_actor(control,user,'clients.write'); require(locked_actor(control,user,permission),permission)
    elif workspace and workspace!=user['code']:
        raise HTTPException(403,'Company workspace mismatch')
    code=workspace if user['code']=='platform' else user['code']
    try:
        with scope(code) as conn:
            if write:
                if user['code']!='platform': locked_actor(conn,user,permission)
                conn.execute('SELECT pg_advisory_xact_lock(4001)')
            yield conn,code
    except HTTPException as exc:
        if exc.status_code==401 and user['code']=='platform':
            raise HTTPException(409,'Selected company is unavailable, suspended or its licence has expired') from exc
        raise

def get(conn,table,id):
    row=conn.execute(sql.SQL('SELECT * FROM {} WHERE id=%s').format(sql.Identifier(table)),(id,)).fetchone()
    if not row: raise HTTPException(404,'Record not found in this company')
    return row

def active_version(conn,route_id):
    row=conn.execute('SELECT * FROM route_versions WHERE route_id=%s AND active',(route_id,)).fetchone()
    if not row: raise HTTPException(409,'Route has no active version')
    return row

def direction_rows(rows,direction):
    selected=[row for row in rows if row['direction']==direction]
    if direction=='down' and not selected:
        outward=[row for row in rows if row['direction']=='up']
        return [{**row,'direction':'down','sequence':index,'generated':True}
                for index,row in enumerate(reversed(outward),1)]
    return selected

def refresh_geometry(conn,version_id):
    conn.execute('''WITH ordered AS (SELECT direction,sequence,location FROM route_stops WHERE route_version_id=%s),
      lines AS (SELECT
        CASE WHEN count(*) FILTER (WHERE direction='up')>=2 THEN ST_MakeLine(location ORDER BY sequence) FILTER (WHERE direction='up') END AS up_shape,
        CASE WHEN count(*) FILTER (WHERE direction='down')>=2 THEN ST_MakeLine(location ORDER BY sequence) FILTER (WHERE direction='down') END AS down_shape
        FROM ordered)
      UPDATE route_versions v SET up_shape=lines.up_shape,down_shape=COALESCE(lines.down_shape,ST_Reverse(lines.up_shape)),
        up_distance_m=COALESCE(ST_Length(lines.up_shape::geography),0),
        down_distance_m=COALESCE(ST_Length(COALESCE(lines.down_shape,ST_Reverse(lines.up_shape))::geography),0),
        distance_m=COALESCE(ST_Length(lines.up_shape::geography),0)+COALESCE(ST_Length(COALESCE(lines.down_shape,ST_Reverse(lines.up_shape))::geography),0),
        shape=COALESCE(lines.up_shape,lines.down_shape) FROM lines WHERE v.id=%s''',(version_id,version_id))

def version_detail(conn,route,version):
    rows=conn.execute('''SELECT direction,sequence,stop_id AS id,name,name_hi,name_mr,name_gu,latitude,longitude,address,landmark,stop_active AS active
      FROM route_stops WHERE route_version_id=%s ORDER BY direction,sequence''',(version['id'],)).fetchall()
    down=direction_rows(rows,'down')
    return {'route':route,'version':version,'up':direction_rows(rows,'up'),'down':down,
            'down_auto':bool(down and down[0].get('generated'))}

class Route(BaseModel):
    name:str=Field(min_length=2,max_length=120)
    code:str=Field(min_length=2,max_length=32,pattern=r'^[A-Z0-9-]+$')
    status:Literal['active','inactive']='active'
    @field_validator('code',mode='before')
    @classmethod
    def norm(cls,v): return re.sub(r'[\s_]+','-',v.strip()).upper() if isinstance(v,str) else v

class Stop(BaseModel):
    name:str=Field(min_length=2,max_length=120)
    name_hi:str|None=Field(default=None,max_length=160)
    name_mr:str|None=Field(default=None,max_length=160)
    name_gu:str|None=Field(default=None,max_length=160)
    latitude:float=Field(ge=-90,le=90)
    longitude:float=Field(ge=-180,le=180)
    address:str=Field(default='',max_length=240)
    landmark:str=Field(default='',max_length=160)
    active:bool=True

class StopImport(BaseModel):
    csv_text:str=Field(min_length=1,max_length=131072)
    preview:bool=True

STOP_IMPORT_COLUMNS=('name','latitude','longitude','name_hi','name_mr','name_gu','address','landmark','active')

def parse_stop_import(csv_text:str):
    try:
        reader=csv.DictReader(io.StringIO(csv_text,newline=''),strict=True)
        headers=reader.fieldnames or []
        if len(headers)!=len(set(headers)) or any(h not in STOP_IMPORT_COLUMNS for h in headers) or not {'name','latitude','longitude'}<=set(headers):
            raise HTTPException(422,'CSV needs name, latitude, longitude headers; optional headers: name_hi, name_mr, name_gu, address, landmark, active')
        rows=[]; seen=set()
        for line,row in enumerate(reader,2):
            if line>201: raise HTTPException(422,'Import supports at most 200 stops')
            if None in row or not any((v or '').strip() for v in row.values()): raise HTTPException(422,f'Row {line}: incomplete or empty CSV row')
            raw={k:(v or '').strip() for k,v in row.items()}
            if raw.get('active','').lower() not in ('','true','false','1','0'):
                raise HTTPException(422,f'Row {line}: active must be true or false')
            raw['active']=raw.get('active','').lower() not in ('false','0')
            try: stop=Stop.model_validate(raw)
            except ValidationError as exc:
                field=exc.errors()[0]['loc'][0]
                raise HTTPException(422,f'Row {line}: invalid {field}') from exc
            key=(stop.name.casefold(),round(stop.latitude,6),round(stop.longitude,6))
            if key in seen: raise HTTPException(422,f'Row {line}: duplicate stop in CSV')
            seen.add(key); rows.append(stop)
        if not rows: raise HTTPException(422,'CSV has no stops')
        return rows
    except csv.Error as exc:
        raise HTTPException(422,'Malformed CSV file') from exc

class OrderedStops(BaseModel):
    stop_ids:list[uuid.UUID]=Field(max_length=500)
    @field_validator('stop_ids')
    @classmethod
    def unique(cls,v):
        if len(v)!=len(set(v)): raise ValueError('A stop can appear once in each direction')
        return v

class RouteStopDelete(BaseModel):
    kind: Literal['routes','stops']
    ids: list[uuid.UUID] = Field(min_length=1,max_length=100)
    @field_validator('ids')
    @classmethod
    def unique_delete_ids(cls, ids):
        if len(set(ids)) != len(ids): raise ValueError('Select each record once')
        return ids

@router.post('/routes-and-stops/bulk-delete')
def bulk_delete_routes_stops(data:RouteStopDelete,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        selected=conn.execute(sql.SQL('SELECT id FROM {} WHERE id=ANY(%s) FOR UPDATE').format(sql.Identifier(data.kind)),(data.ids,)).fetchall()
        if len(selected)!=len(data.ids): raise HTTPException(404,'One or more records were not found in this company')
        if data.kind=='routes':
            used=conn.execute('SELECT 1 FROM device_trips WHERE route_id=ANY(%s) LIMIT 1',(data.ids,)).fetchone()
            if used: raise HTTPException(409,'A route has trip history. Mark it inactive instead of deleting it.')
            linked=conn.execute('SELECT 1 FROM buses WHERE route_id=ANY(%s) LIMIT 1',(data.ids,)).fetchone()
            if linked: raise HTTPException(409,'Unassign this route from its bus before deleting it.')
            conn.execute('DELETE FROM route_stops WHERE route_version_id IN (SELECT id FROM route_versions WHERE route_id=ANY(%s))',(data.ids,))
            conn.execute('DELETE FROM route_versions WHERE route_id=ANY(%s)',(data.ids,))
            conn.execute('DELETE FROM routes WHERE id=ANY(%s)',(data.ids,))
        else:
            used=conn.execute('SELECT 1 FROM route_stops WHERE stop_id=ANY(%s) LIMIT 1',(data.ids,)).fetchone()
            if used: raise HTTPException(409,'A stop is on a route. Remove it from all route versions or mark it inactive first.')
            conn.execute('DELETE FROM stops WHERE id=ANY(%s)',(data.ids,))
        audit(conn,user['id'],'routes.bulk_deleted',{'kind':data.kind,'count':len(data.ids)})
    return {'deleted':len(data.ids)}

@router.get('/routes')
def routes(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with route_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT r.*,v.id AS version_id,v.version,v.distance_m,
          (SELECT b.registration FROM buses b WHERE b.route_id=r.id LIMIT 1) AS assigned_bus_registration,
          (SELECT count(*) FROM route_stops rs WHERE rs.route_version_id=v.id AND rs.direction='up') AS up_stops,
          COALESCE(NULLIF((SELECT count(*) FROM route_stops rs WHERE rs.route_version_id=v.id AND rs.direction='down'),0),
            (SELECT count(*) FROM route_stops rs WHERE rs.route_version_id=v.id AND rs.direction='up')) AS down_stops,
          NOT EXISTS(SELECT 1 FROM route_stops rs WHERE rs.route_version_id=v.id AND rs.direction='down') AS down_auto
          FROM routes r JOIN route_versions v ON v.route_id=r.id AND v.active
          WHERE (%s='' OR r.name ILIKE %s OR r.code ILIKE %s) ORDER BY r.created_at DESC,r.id LIMIT %s OFFSET %s''',(q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.post('/routes',status_code=201)
def create_route(data:Route,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        rid=uuid.uuid4(); vid=uuid.uuid4()
        conn.execute('INSERT INTO routes(id,name,code,status) VALUES(%s,%s,%s,%s)',(rid,data.name,data.code,data.status))
        conn.execute('INSERT INTO route_versions(id,route_id,version,created_by) VALUES(%s,%s,1,%s)',(vid,rid,user['id']))
        audit(conn,user['id'],'route.created',{'route_id':str(rid),'version_id':str(vid)})
    return {'id':rid,'version_id':vid}

@router.put('/routes/{id}')
def update_route(id:uuid.UUID,data:Route,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        get(conn,'routes',id); conn.execute('UPDATE routes SET name=%s,code=%s,status=%s,updated_at=now() WHERE id=%s',(data.name,data.code,data.status,id))
        audit(conn,user['id'],'route.updated',{'route_id':str(id)})
    return {'ok':True}

@router.post('/routes/{id}/versions',status_code=201)
def new_version(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        old=active_version(conn,id); vid=uuid.uuid4()
        conn.execute('UPDATE route_versions SET active=false WHERE id=%s',(old['id'],))
        conn.execute('''INSERT INTO route_versions(id,route_id,version,created_by,shape,distance_m,up_shape,down_shape,up_distance_m,down_distance_m)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',(vid,id,old['version']+1,user['id'],old['shape'],old['distance_m'],old['up_shape'],old['down_shape'],old['up_distance_m'],old['down_distance_m']))
        conn.execute('''INSERT INTO route_stops(id,route_version_id,stop_id,direction,sequence,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,stop_active)
          SELECT gen_random_uuid(),%s,stop_id,direction,sequence,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,stop_active
          FROM route_stops WHERE route_version_id=%s''',(vid,old['id']))
        audit(conn,user['id'],'route.version_created',{'route_id':str(id),'version_id':str(vid),'version':old['version']+1})
    return {'id':vid,'version':old['version']+1}

@router.get('/routes/{id}')
def route_detail(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace) as (conn,_):
        r=get(conn,'routes',id); v=active_version(conn,id)
        return version_detail(conn,r,v)

@router.get('/routes/{id}/versions')
def route_versions(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace) as (conn,_):
        get(conn,'routes',id)
        return conn.execute('SELECT * FROM route_versions WHERE route_id=%s ORDER BY version DESC',(id,)).fetchall()

@router.get('/routes/{id}/versions/{version_id}')
def historical_version(id:uuid.UUID,version_id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace) as (conn,_):
        route=get(conn,'routes',id)
        version=conn.execute('SELECT * FROM route_versions WHERE id=%s AND route_id=%s',(version_id,id)).fetchone()
        if not version: raise HTTPException(404,'Version not found in this route')
        return version_detail(conn,route,version)

@router.get('/stops')
def stops(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with route_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT * FROM stops WHERE (%s='' OR name ILIKE %s OR address ILIKE %s) ORDER BY created_at DESC,id LIMIT %s OFFSET %s''',(q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.get('/stops/resolve-link')
def stop_from_link(link:str=Query(min_length=15,max_length=2048),user=Depends(principal)):
    require(user,'routes.read')
    return resolve_google_link(link)

@router.get('/stops/map-search')
def stop_map_search(q:str=Query(min_length=3,max_length=120),user=Depends(principal)):
    require(user,'routes.read')
    rate_limit('map-search-user:'+str(user['id']),30,3600)
    return search_places(q)

@router.get('/stops/name-suggestions')
def stop_name_suggestions(name:str=Query(min_length=2,max_length=100),user=Depends(principal)):
    """Editable phonetic script suggestions; they are not verified translations."""
    require(user,'routes.read')
    from indic_transliteration import sanscript
    value=name.strip()
    if not value: raise HTTPException(422,'Enter a stop name')
    if any('\u0900' <= char <= '\u097f' for char in value):
        devanagari=value
        gujarati=sanscript.transliterate(value,sanscript.DEVANAGARI,sanscript.GUJARATI)
    elif any('\u0a80' <= char <= '\u0aff' for char in value):
        gujarati=value
        devanagari=sanscript.transliterate(value,sanscript.GUJARATI,sanscript.DEVANAGARI)
    else:
        devanagari=sanscript.transliterate(value,sanscript.ITRANS,sanscript.DEVANAGARI)
        gujarati=sanscript.transliterate(value,sanscript.ITRANS,sanscript.GUJARATI)
    return {'name_hi':devanagari,'name_mr':devanagari,'name_gu':gujarati,'kind':'phonetic_draft'}

@router.post('/stops',status_code=201)
def create_stop(data:Stop,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        id=uuid.uuid4(); conn.execute('''INSERT INTO stops(id,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,active)
          VALUES(%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s)''',(id,data.name,data.name_hi,data.name_mr,data.name_gu,data.latitude,data.longitude,data.longitude,data.latitude,data.address,data.landmark,data.active))
        audit(conn,user['id'],'stop.created',{'stop_id':str(id)})
    return {'id':id}

@router.post('/stops/import')
def import_stops(data:StopImport,workspace:str|None=None,user=Depends(principal)):
    rows=parse_stop_import(data.csv_text)
    with route_scope(user,workspace,True) as (conn,_):
        duplicates=[]
        for line,stop in enumerate(rows,2):
            existing=conn.execute('''SELECT id FROM stops WHERE lower(name)=lower(%s)
                AND round(latitude::numeric,6)=round(%s::numeric,6)
                AND round(longitude::numeric,6)=round(%s::numeric,6) LIMIT 1''',(stop.name,stop.latitude,stop.longitude)).fetchone()
            if existing: duplicates.append(line)
        if duplicates: raise HTTPException(409,'Existing stops match CSV rows: '+', '.join(map(str,duplicates[:10])))
        if not data.preview:
            for stop in rows:
                sid=uuid.uuid4()
                conn.execute('''INSERT INTO stops(id,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,active)
                  VALUES(%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s)''',
                  (sid,stop.name,stop.name_hi,stop.name_mr,stop.name_gu,stop.latitude,stop.longitude,stop.longitude,stop.latitude,stop.address,stop.landmark,stop.active))
            audit(conn,user['id'],'stops.imported',{'count':len(rows)})
    return {'count':len(rows),'preview':data.preview,'rows':[r.model_dump() for r in rows] if data.preview else []}

@router.put('/stops/{id}')
def update_stop(id:uuid.UUID,data:Stop,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        get(conn,'stops',id); conn.execute('''UPDATE stops SET name=%s,name_hi=%s,name_mr=%s,name_gu=%s,latitude=%s,longitude=%s,
          location=ST_SetSRID(ST_MakePoint(%s,%s),4326),address=%s,landmark=%s,active=%s,updated_at=now() WHERE id=%s''',(data.name,data.name_hi,data.name_mr,data.name_gu,data.latitude,data.longitude,data.longitude,data.latitude,data.address,data.landmark,data.active,id))
        versions=conn.execute('''UPDATE route_stops rs SET name=s.name,name_hi=s.name_hi,name_mr=s.name_mr,name_gu=s.name_gu,latitude=s.latitude,longitude=s.longitude,
          location=s.location,address=s.address,landmark=s.landmark,stop_active=s.active
          FROM stops s,route_versions v WHERE rs.stop_id=s.id AND rs.stop_id=%s AND v.id=rs.route_version_id AND v.active
          RETURNING rs.route_version_id''',(id,)).fetchall()
        for version_id in {row['route_version_id'] for row in versions}: refresh_geometry(conn,version_id)
        audit(conn,user['id'],'stop.updated',{'stop_id':str(id)})
    return {'ok':True}

@router.put('/routes/{id}/directions/{direction}/stops')
def replace_direction(id:uuid.UUID,direction:Literal['up','down'],data:OrderedStops,workspace:str|None=None,user=Depends(principal)):
    with route_scope(user,workspace,True) as (conn,_):
        get(conn,'routes',id); v=active_version(conn,id)
        if data.stop_ids:
            rows=conn.execute('SELECT id,active FROM stops WHERE id=ANY(%s)',(data.stop_ids,)).fetchall()
            if len(rows)!=len(data.stop_ids) or not all(r['active'] for r in rows): raise HTTPException(409,'Each selected stop must exist and be active')
        if direction=='up':
            existing=conn.execute('''SELECT direction,stop_id FROM route_stops WHERE route_version_id=%s
              ORDER BY direction,sequence''',(v['id'],)).fetchall()
            outward=[row['stop_id'] for row in existing if row['direction']=='up']
            returning=[row['stop_id'] for row in existing if row['direction']=='down']
            # Older Quick Setup versions stored a reversed copy. Convert only
            # exact mirrors to generated return order; distinct return paths stay intact.
            if returning and returning==list(reversed(outward)):
                conn.execute("DELETE FROM route_stops WHERE route_version_id=%s AND direction='down'",(v['id'],))
        conn.execute('DELETE FROM route_stops WHERE route_version_id=%s AND direction=%s',(v['id'],direction))
        for sequence,stop_id in enumerate(data.stop_ids,1):
            conn.execute('''INSERT INTO route_stops(id,route_version_id,stop_id,direction,sequence,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,stop_active)
              SELECT %s,%s,id,%s,%s,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,active FROM stops WHERE id=%s''',(uuid.uuid4(),v['id'],direction,sequence,stop_id))
        refresh_geometry(conn,v['id']); audit(conn,user['id'],'route.direction_reordered',{'route_id':str(id),'version_id':str(v['id']),'direction':direction,'stops':len(data.stop_ids)})
    return {'ok':True}

@router.get('/device/routes')
def device_routes(request:Request):
    with device_scope(request) as (conn,device,_):
        return conn.execute('''SELECT r.id,r.name,r.code,v.id AS version_id,v.version
            FROM routes r JOIN route_versions v ON v.route_id=r.id AND v.active
            JOIN buses b ON b.id=%s
            WHERE r.status='active' AND r.id=b.route_id
            ORDER BY r.name LIMIT 100''',(device['bus_id'],)).fetchall()

@router.get('/device/route-candidates')
def device_route_candidates(request:Request):
    """Small, tenant-local waypoint snapshots for on-device GPS route matching."""
    with device_scope(request) as (conn,device,_):
        routes=conn.execute('''SELECT r.id,r.name,r.code,v.id AS version_id
            FROM routes r JOIN route_versions v ON v.route_id=r.id AND v.active
            JOIN buses b ON b.id=%s
            WHERE r.status='active' AND r.id=b.route_id
            ORDER BY r.name LIMIT 100''',(device['bus_id'],)).fetchall()
        if not routes:return []
        rows=conn.execute('''SELECT route_version_id,direction,sequence,stop_id AS id,
                latitude,longitude,name FROM route_stops
            WHERE route_version_id=ANY(%s) ORDER BY route_version_id,direction,sequence''',
            ([route['version_id'] for route in routes],)).fetchall()
        by_version={route['version_id']:[] for route in routes}
        for row in rows:by_version[row['route_version_id']].append(row)
        return [{**route,'up':direction_rows(by_version[route['version_id']],'up'),
                 'down':direction_rows(by_version[route['version_id']],'down')}
                for route in routes]

@router.get('/device/routes/{id}')
def device_route_manifest(id:uuid.UUID,request:Request):
    with device_scope(request) as (conn,device,code):
        route=conn.execute('''SELECT r.id,r.name,r.code FROM routes r JOIN buses b ON b.id=%s
            WHERE r.id=%s AND r.status='active' AND b.route_id=r.id''',
            (device['bus_id'],id)).fetchone()
        if not route: raise HTTPException(404,'Route unavailable')
        version=active_version(conn,id)
        rows=conn.execute('''SELECT direction,sequence,stop_id AS id,name,name_hi,name_mr,name_gu,latitude,longitude
            FROM route_stops WHERE route_version_id=%s ORDER BY direction,sequence''',(version['id'],)).fetchall()
        preferences=conn.execute("SELECT value FROM settings WHERE key='announcements'").fetchone()
        languages=[language for language in (preferences['value'].get('languages',list(LANGUAGES)) if preferences else LANGUAGES) if language in LANGUAGES]
        return {'route':route,'version_id':version['id'],'version':version['version'],
                'announcement_languages':languages,
                'up':attach_audio(direction_rows(rows,'up'),code,version['id'],languages),
                'down':attach_audio(direction_rows(rows,'down'),code,version['id'],languages),
                'down_auto':not any(x['direction']=='down' for x in rows)}

@router.get('/device/audio/{version_id}/{stop_id}/{language}')
def device_audio(version_id:uuid.UUID,stop_id:uuid.UUID,language:str,request:Request):
    if language not in LANGUAGES: raise HTTPException(404,'Audio unavailable')
    with device_scope(request) as (conn,_,code):
        row=conn.execute('''SELECT rs.stop_id AS id,rs.name,rs.name_hi,rs.name_mr,rs.name_gu
            FROM route_stops rs JOIN route_versions v ON v.id=rs.route_version_id
            JOIN routes r ON r.id=v.route_id WHERE v.id=%s AND v.active AND r.status='active'
            AND rs.stop_id=%s LIMIT 1''',(version_id,stop_id)).fetchone()
        if not row or not asset_metadata(code,version_id,row,language):
            raise HTTPException(404,'Audio unavailable')
        path=audio_key(code,version_id,stop_id,language).with_suffix('.wav')
        return FileResponse(path,media_type='audio/wav',headers={'Cache-Control':'private, max-age=86400'})
