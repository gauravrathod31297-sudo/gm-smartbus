"""Tenant fleet inventory, exclusive assignments and revocable device credentials."""
import json, re, secrets, uuid
from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator, AwareDatetime
from psycopg import sql
from psycopg.errors import UniqueViolation, ForeignKeyViolation
from psycopg.types.json import Jsonb
from redis import Redis
from redis.exceptions import RedisError
from fastapi.encoders import jsonable_encoder
from .config import settings
from .db import master, scope
from .security import principal, require, audit, rate_limit, digest, challenge_digest, hasher, DUMMY
from .administration import locked_actor

router=APIRouter()

@contextmanager
def fleet_scope(user,workspace,write=False):
    permission='fleet.write' if write else 'fleet.read'
    require(user,permission)
    if user['code']=='platform':
        require(user,'clients.write' if write else 'clients.read')
        if not workspace or workspace=='platform': raise HTTPException(422,'Select a company workspace')
        if write:
            with master() as control:
                locked_actor(control,user,'clients.write')
                require(locked_actor(control,user,permission),permission)
    elif workspace and workspace!=user['code']:
        raise HTTPException(403,'Company workspace mismatch')
    code=workspace if user['code']=='platform' else user['code']
    try:
        with scope(code) as conn:
            if write:
                if user['code']!='platform': locked_actor(conn,user,permission)
                conn.execute('SELECT pg_advisory_xact_lock(3001)')
            yield conn,code
    except HTTPException as exc:
        if exc.status_code==401 and user['code']=='platform':
            raise HTTPException(409,'Selected company is unavailable, suspended or its licence has expired') from exc
        raise

def record(conn,table,id):
    query=sql.SQL('SELECT * FROM {} WHERE id=%s').format(sql.Identifier(table))
    if table=='devices': query+=sql.SQL(' AND deleted_at IS NULL')
    row=conn.execute(query,(id,)).fetchone()
    if not row: raise HTTPException(404,'Record not found in this company')
    return row

def invalidate(conn,id):
    if id:
        conn.execute('''UPDATE devices SET token_hash=NULL,token_expires_at=NULL,activation_hash=NULL,
            activation_expires_at=NULL,activation_attempts=0,last_seen_at=NULL,
            battery_percent=NULL,gps_enabled=NULL,app_version=NULL WHERE id=%s''',(id,))

def issue_pairing_otp(workspace,id):
    """Reserve a short, globally unique OTP without storing its plaintext in Redis."""
    cache=Redis.from_url(settings().redis_url)
    reverse=f'device-pair-device:{workspace}:{id}'
    previous=cache.get(reverse)
    if previous: cache.delete('device-pair:'+previous.decode())
    for _ in range(30):
        otp=f'{secrets.randbelow(90_000_000)+10_000_000:08d}'
        hashed=challenge_digest('device-pair',otp)
        if cache.set('device-pair:'+hashed,f'{workspace}:{id}',nx=True,ex=600):
            cache.set(reverse,hashed,ex=600)
            return otp
    raise HTTPException(503,'Unable to issue a pairing OTP; please retry')

def unassigned(conn,column,id):
    row=conn.execute(sql.SQL('SELECT 1 FROM bus_assignments WHERE {}=%s AND ended_at IS NULL').format(sql.Identifier(column)),(id,)).fetchone()
    if row: raise HTTPException(409,'Unassign this record from its bus first')

class Bus(BaseModel):
    name: str = Field(min_length=2,max_length=100)
    registration: str = Field(min_length=3,max_length=32,pattern=r'^[A-Z0-9-]+$')
    capacity: int = Field(ge=1,le=200,default=40)
    status: Literal['active','maintenance','inactive']='active'
    route_id: uuid.UUID | None = None
    @field_validator('registration',mode='before')
    @classmethod
    def normalize(cls,value): return re.sub(r'[\s-]+','',value).upper() if isinstance(value,str) else value

class Driver(BaseModel):
    name: str = Field(min_length=2,max_length=100)
    phone: str = Field(default='',max_length=24,pattern=r'^[+0-9 ()-]*$')
    licence_number: str = Field(min_length=3,max_length=64,pattern=r'^[A-Z0-9-]+$')
    licence_expires_on: date
    active: bool=True
    @field_validator('licence_number',mode='before')
    @classmethod
    def normalize(cls,value): return re.sub(r'\s+','',value).upper() if isinstance(value,str) else value

class Device(BaseModel):
    name: str = Field(min_length=2,max_length=100)
    serial_number: str = Field(default='',max_length=100,pattern=r'^(?:|[A-Z0-9._-]{3,100})$')
    active: bool=True
    platform: Literal['android','linux','iphone_web']='android'
    @field_validator('serial_number',mode='before')
    @classmethod
    def normalize(cls,value): return value.strip().upper() if isinstance(value,str) else value

def generate_device_serial(conn):
    """Reuse a deleted numeric serial when free; otherwise draw a unique random 10-digit one."""
    reusable=conn.execute('''SELECT DISTINCT old.serial_number FROM devices old
        WHERE old.deleted_at IS NOT NULL AND old.serial_number ~ '^[0-9]{8,12}$'
        AND NOT EXISTS (SELECT 1 FROM devices active
            WHERE active.deleted_at IS NULL AND active.serial_number=old.serial_number)
        ORDER BY old.serial_number LIMIT 1''').fetchone()
    if reusable: return reusable['serial_number']
    for _ in range(100):
        serial=str(secrets.randbelow(9_000_000_000)+1_000_000_000)
        if not conn.execute('SELECT 1 FROM devices WHERE deleted_at IS NULL AND serial_number=%s',(serial,)).fetchone():
            return serial
    raise HTTPException(503,'Unable to allocate a device serial; please retry')

class FleetDelete(BaseModel):
    kind: Literal['buses','drivers','devices']
    ids: list[uuid.UUID] = Field(min_length=1,max_length=100)
    @field_validator('ids')
    @classmethod
    def unique_ids(cls,value):
        if len(value)!=len(set(value)): raise ValueError('Select each record once')
        return value

@router.post('/fleet/bulk-delete')
def delete_fleet_records(data:FleetDelete,workspace:str|None=None,user=Depends(principal)):
    column={'buses':'bus_id','drivers':'driver_id','devices':'device_id'}[data.kind]
    with fleet_scope(user,workspace,True) as (conn,_):
        selection=sql.SQL('SELECT id FROM {} WHERE id=ANY(%s)').format(sql.Identifier(data.kind))
        if data.kind=='devices': selection+=sql.SQL(' AND deleted_at IS NULL')
        selected=conn.execute(selection+sql.SQL(' FOR UPDATE'),(data.ids,)).fetchall()
        if len(selected)!=len(data.ids): raise HTTPException(404,'One or more records were not found in this company')
        if data.kind=='devices':
            open_trip=conn.execute('SELECT 1 FROM device_trips WHERE device_id=ANY(%s) AND ended_at IS NULL LIMIT 1',(data.ids,)).fetchone()
            if open_trip: raise HTTPException(409,'End the active trip before removing this device')
            assignments=conn.execute('''SELECT id,bus_id,driver_id FROM bus_assignments
                WHERE device_id=ANY(%s) AND ended_at IS NULL FOR UPDATE''',(data.ids,)).fetchall()
            for assignment in assignments:
                conn.execute('UPDATE bus_assignments SET ended_at=now() WHERE id=%s',(assignment['id'],))
                if assignment['driver_id']:
                    conn.execute('''INSERT INTO bus_assignments(id,bus_id,driver_id,device_id,assigned_by)
                        VALUES(%s,%s,%s,NULL,%s)''',(uuid.uuid4(),assignment['bus_id'],assignment['driver_id'],user['id']))
            for device_id in data.ids: invalidate(conn,device_id)
            conn.execute('UPDATE devices SET active=false,deleted_at=now() WHERE id=ANY(%s)',(data.ids,))
            audit(conn,user['id'],'fleet.devices_removed',{'count':len(data.ids),'unassigned_buses':len(assignments)})
            return {'deleted':len(data.ids),'unassigned_buses':len(assignments)}
        used=conn.execute(sql.SQL('SELECT 1 FROM bus_assignments WHERE {}=ANY(%s) LIMIT 1').format(sql.Identifier(column)),(data.ids,)).fetchone()
        if used: raise HTTPException(409,'A selected record has bus assignment history. Unassign and deactivate it instead of deleting history.')
        try:
            conn.execute(sql.SQL('DELETE FROM {} WHERE id=ANY(%s)').format(sql.Identifier(data.kind)),(data.ids,))
        except ForeignKeyViolation as exc:
            raise HTTPException(409,'A selected record is used in trip or tracking history and cannot be deleted') from exc
        audit(conn,user['id'],'fleet.bulk_deleted',{'kind':data.kind,'count':len(data.ids)})
    return {'deleted':len(data.ids)}

@router.post('/fleet/devices/{id}/announcement-test')
def request_announcement_test(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    require(user,'announcements.write')
    with fleet_scope(user,workspace,True) as (conn,_):
        row=record(conn,'devices',id)
        if row['platform'] not in ('linux','android') or not row['active'] or not row['token_hash']:
            raise HTTPException(409,'Activate this device before testing announcements')
        recent=conn.execute("SELECT count(*) AS n FROM device_commands WHERE device_id=%s AND created_at>now()-interval '1 hour'",(id,)).fetchone()['n']
        if recent>=5: raise HTTPException(429,'Maximum five announcement tests per device per hour')
        command_id=uuid.uuid4()
        expiry=timedelta(minutes=30 if row['platform']=='android' else 5)
        conn.execute("INSERT INTO device_commands(id,device_id,kind,payload,expires_at) VALUES(%s,%s,'announcement_test',%s,%s)",
            (command_id,id,Jsonb({}),datetime.now(timezone.utc)+expiry))
        audit(conn,user['id'],'device.announcement_test_requested',{'device_id':str(id),'command_id':str(command_id)})
    return {'id':command_id,'status':'pending'}

@router.get('/fleet/devices/{id}/announcement-test/latest')
def latest_announcement_test(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        record(conn,'devices',id)
        return conn.execute("SELECT id,CASE WHEN status='pending' AND expires_at<=now() THEN 'expired' ELSE status END AS status,created_at,handled_at,result FROM device_commands WHERE device_id=%s AND kind='announcement_test' ORDER BY created_at DESC LIMIT 1",(id,)).fetchone()

@router.get('/fleet/buses')
def buses(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT b.*,a.driver_id,a.device_id,d.name AS driver_name,v.name AS device_name,r.name AS route_name
          FROM buses b LEFT JOIN bus_assignments a ON a.bus_id=b.id AND a.ended_at IS NULL
          LEFT JOIN drivers d ON d.id=a.driver_id LEFT JOIN devices v ON v.id=a.device_id
          LEFT JOIN routes r ON r.id=b.route_id
          WHERE (%s='' OR b.name ILIKE %s OR b.registration ILIKE %s) ORDER BY b.created_at DESC,b.id LIMIT %s OFFSET %s''',(q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.get('/fleet/buses/analytics')
def bus_analytics(workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT
          count(*) AS total,
          count(*) FILTER (WHERE b.status='active') AS active,
          count(*) FILTER (WHERE b.status='maintenance') AS maintenance,
          count(*) FILTER (WHERE b.status='inactive') AS inactive,
          count(*) FILTER (WHERE b.route_id IS NOT NULL) AS with_route,
          count(*) FILTER (WHERE a.driver_id IS NOT NULL) AS with_driver,
          count(*) FILTER (WHERE a.device_id IS NOT NULL) AS with_device,
          count(*) FILTER (WHERE b.status='active' AND b.route_id IS NOT NULL
            AND a.driver_id IS NOT NULL AND a.device_id IS NOT NULL) AS ready,
          count(*) FILTER (WHERE b.status='active' AND (b.route_id IS NULL
            OR a.driver_id IS NULL OR a.device_id IS NULL)) AS needs_setup,
          count(*) FILTER (WHERE v.last_seen_at > now()-interval '90 seconds'
            AND v.active AND v.deleted_at IS NULL) AS online,
          count(*) FILTER (WHERE EXISTS (SELECT 1 FROM device_trips t
            WHERE t.bus_id=b.id AND t.ended_at IS NULL)) AS trips_running,
          COALESCE(sum(b.capacity) FILTER (WHERE b.status='active'),0) AS active_seats
          FROM buses b LEFT JOIN bus_assignments a ON a.bus_id=b.id AND a.ended_at IS NULL
          LEFT JOIN devices v ON v.id=a.device_id''').fetchone()

@router.post('/fleet/buses',status_code=201)
def create_bus(data:Bus,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        if data.route_id and not conn.execute("SELECT 1 FROM routes WHERE id=%s AND status='active'",(data.route_id,)).fetchone():
            raise HTTPException(404,'Active route not found in this company')
        if data.route_id and conn.execute('SELECT 1 FROM buses WHERE route_id=%s',(data.route_id,)).fetchone():
            raise HTTPException(409,'This route is already assigned to another bus')
        id=uuid.uuid4(); conn.execute('INSERT INTO buses(id,name,registration,capacity,status,route_id) VALUES(%s,%s,%s,%s,%s,%s)',(id,data.name,data.registration,data.capacity,data.status,data.route_id))
        audit(conn,user['id'],'bus.created',{'bus_id':str(id)})
    return {'id':id}

@router.put('/fleet/buses/{id}')
def update_bus(id:uuid.UUID,data:Bus,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        bus=record(conn,'buses',id)
        route_id=data.route_id if 'route_id' in data.model_fields_set else bus['route_id']
        if data.status!='active': unassigned(conn,'bus_id',id)
        if route_id and not conn.execute("SELECT 1 FROM routes WHERE id=%s AND status='active'",(route_id,)).fetchone():
            raise HTTPException(404,'Active route not found in this company')
        if route_id and conn.execute('SELECT 1 FROM buses WHERE route_id=%s AND id<>%s',(route_id,id)).fetchone():
            raise HTTPException(409,'This route is already assigned to another bus')
        if bus['route_id']!=route_id and conn.execute('SELECT 1 FROM device_trips WHERE bus_id=%s AND ended_at IS NULL AND route_id IS DISTINCT FROM %s LIMIT 1',(id,route_id)).fetchone():
            raise HTTPException(409,'Finish the active trip before changing this bus route')
        conn.execute('UPDATE buses SET name=%s,registration=%s,capacity=%s,status=%s,route_id=%s WHERE id=%s',(data.name,data.registration,data.capacity,data.status,route_id,id))
        audit(conn,user['id'],'bus.updated',{'bus_id':str(id)})
    return {'ok':True}

class BusRoute(BaseModel):
    route_id: uuid.UUID | None = None

@router.put('/fleet/buses/{id}/route')
def assign_bus_route(id:uuid.UUID,data:BusRoute,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        bus=record(conn,'buses',id)
        if data.route_id:
            route=conn.execute("SELECT id FROM routes WHERE id=%s AND status='active'",(data.route_id,)).fetchone()
            if not route: raise HTTPException(404,'Active route not found in this company')
            if conn.execute('SELECT 1 FROM buses WHERE route_id=%s AND id<>%s',(data.route_id,id)).fetchone():
                raise HTTPException(409,'This route is already assigned to another bus')
        if bus['route_id']!=data.route_id and conn.execute(
            'SELECT 1 FROM device_trips WHERE bus_id=%s AND ended_at IS NULL AND route_id IS DISTINCT FROM %s LIMIT 1',(id,data.route_id)).fetchone():
            raise HTTPException(409,'Finish the active trip before changing this bus route')
        conn.execute('UPDATE buses SET route_id=%s WHERE id=%s',(data.route_id,id))
        audit(conn,user['id'],'bus.route_assigned',{'bus_id':str(id),'route_id':str(data.route_id) if data.route_id else None})
    return {'ok':True,'route_id':data.route_id}

@router.get('/fleet/drivers')
def drivers(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT d.*,a.bus_id,b.registration AS bus_registration,
          d.licence_expires_on < CURRENT_DATE AS licence_expired FROM drivers d
          LEFT JOIN bus_assignments a ON a.driver_id=d.id AND a.ended_at IS NULL
          LEFT JOIN buses b ON b.id=a.bus_id WHERE (%s='' OR d.name ILIKE %s OR d.licence_number ILIKE %s) ORDER BY d.created_at DESC,d.id LIMIT %s OFFSET %s''',(q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.get('/fleet/resources/analytics')
def resource_analytics(workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        drivers=conn.execute('''SELECT count(*) AS total,
            count(*) FILTER (WHERE active AND licence_expires_on>=CURRENT_DATE) AS available,
            count(*) FILTER (WHERE active AND licence_expires_on>=CURRENT_DATE
                AND licence_expires_on<=CURRENT_DATE+30) AS expiring_soon,
            count(*) FILTER (WHERE licence_expires_on<CURRENT_DATE) AS expired,
            count(*) FILTER (WHERE EXISTS (SELECT 1 FROM bus_assignments a
                WHERE a.driver_id=d.id AND a.ended_at IS NULL)) AS assigned
            FROM drivers d''').fetchone()
        devices=conn.execute('''SELECT count(*) AS total,
            count(*) FILTER (WHERE active) AS active,
            count(*) FILTER (WHERE active AND last_seen_at>now()-interval '90 seconds') AS online,
            count(*) FILTER (WHERE active AND EXISTS (SELECT 1 FROM device_locations l
                WHERE l.device_id=v.id AND l.recorded_at>now()-interval '90 seconds')) AS gps_recent,
            count(*) FILTER (WHERE EXISTS (SELECT 1 FROM bus_assignments a
                WHERE a.device_id=v.id AND a.ended_at IS NULL)) AS assigned,
            count(*) FILTER (WHERE active AND activation_hash IS NOT NULL
                AND activation_expires_at>now()) AS awaiting_activation
            FROM devices v WHERE deleted_at IS NULL''').fetchone()
    return {'drivers':drivers,'devices':devices}

@router.post('/fleet/drivers',status_code=201)
def create_driver(data:Driver,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        id=uuid.uuid4(); conn.execute('INSERT INTO drivers(id,name,phone,licence_number,licence_expires_on,active) VALUES(%s,%s,%s,%s,%s,%s)',(id,data.name,data.phone,data.licence_number,data.licence_expires_on,data.active))
        audit(conn,user['id'],'driver.created',{'driver_id':str(id)})
    return {'id':id}

@router.put('/fleet/drivers/{id}')
def update_driver(id:uuid.UUID,data:Driver,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        record(conn,'drivers',id)
        if not data.active or data.licence_expires_on<date.today(): unassigned(conn,'driver_id',id)
        conn.execute('UPDATE drivers SET name=%s,phone=%s,licence_number=%s,licence_expires_on=%s,active=%s WHERE id=%s',
            (data.name,data.phone,data.licence_number,data.licence_expires_on,data.active,id))
        audit(conn,user['id'],'driver.updated',{'driver_id':str(id)})
    return {'ok':True}

DEVICE_COLUMNS="""v.id,v.name,v.serial_number,v.platform,v.active,v.created_at,v.last_seen_at,v.battery_percent,v.gps_enabled,v.app_version,
 a.bus_id,b.registration AS bus_registration,
 (SELECT max(recorded_at) FROM device_locations WHERE device_id=v.id) AS last_gps_at,
 (SELECT id FROM device_trips WHERE device_id=v.id AND ended_at IS NULL LIMIT 1) AS open_trip_id,
 (SELECT status FROM device_commands WHERE device_id=v.id AND kind='announcement_test' ORDER BY created_at DESC LIMIT 1) AS announcement_test_status,
 CASE WHEN NOT v.active THEN 'inactive' WHEN v.token_hash IS NOT NULL AND (v.token_expires_at IS NULL OR v.token_expires_at>now()) THEN
 CASE WHEN v.last_seen_at>now()-interval '90 seconds' THEN 'online' ELSE 'offline' END
 WHEN v.activation_hash IS NOT NULL AND v.activation_expires_at>now() THEN 'awaiting activation' ELSE 'not activated' END AS connection_status"""

@router.get('/fleet/devices')
def devices(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('SELECT '+DEVICE_COLUMNS+''' FROM devices v LEFT JOIN bus_assignments a ON a.device_id=v.id AND a.ended_at IS NULL
            LEFT JOIN buses b ON b.id=a.bus_id WHERE v.deleted_at IS NULL AND (%s='' OR v.name ILIKE %s OR v.serial_number ILIKE %s) ORDER BY v.created_at DESC,v.id LIMIT %s OFFSET %s''',(q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.get('/fleet/devices/history')
def removed_devices(workspace:str|None=None,q:str=Query('',max_length=100),limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT id,name,serial_number,platform,created_at,deleted_at
            FROM devices WHERE deleted_at IS NOT NULL
            AND (%s='' OR name ILIKE %s OR serial_number ILIKE %s)
            ORDER BY deleted_at DESC,id LIMIT %s OFFSET %s''',
            (q,'%'+q+'%','%'+q+'%',limit,offset)).fetchall()

@router.post('/fleet/devices',status_code=201)
def create_device(data:Device,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        serial=data.serial_number or generate_device_serial(conn)
        id=uuid.uuid4(); conn.execute('INSERT INTO devices(id,name,serial_number,active,platform) VALUES(%s,%s,%s,%s,%s)',(id,data.name,serial,data.active,data.platform))
        audit(conn,user['id'],'device.created',{'device_id':str(id)})
    return {'id':id,'serial_number':serial}

@router.put('/fleet/devices/{id}')
def update_device(id:uuid.UUID,data:Device,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        if not data.serial_number: raise HTTPException(422,'Device serial number is required when editing')
        row=record(conn,'devices',id)
        if not data.active: unassigned(conn,'device_id',id)
        if not data.active or data.serial_number!=row['serial_number'] or data.platform!=row['platform']: invalidate(conn,id)
        conn.execute('UPDATE devices SET name=%s,serial_number=%s,active=%s,platform=%s WHERE id=%s',(data.name,data.serial_number,data.active,data.platform,id))
        audit(conn,user['id'],'device.updated',{'device_id':str(id)})
    return {'ok':True}

class Assignment(BaseModel):
    driver_id: uuid.UUID|None=None
    device_id: uuid.UUID|None=None

@router.put('/fleet/buses/{id}/assignment')
def assign(id:uuid.UUID,data:Assignment,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        bus=record(conn,'buses',id)
        if (data.driver_id or data.device_id) and bus['status']!='active': raise HTTPException(409,'Bus must be active')
        if data.driver_id:
            driver=record(conn,'drivers',data.driver_id)
            if not driver['active'] or driver['licence_expires_on']<date.today(): raise HTTPException(409,'Driver must be active with an unexpired licence')
        if data.device_id:
            if not record(conn,'devices',data.device_id)['active']: raise HTTPException(409,'Device must be active')
        old=conn.execute('SELECT * FROM bus_assignments WHERE bus_id=%s AND ended_at IS NULL',(id,)).fetchone()
        if old and old['driver_id']==data.driver_id and old['device_id']==data.device_id: return {'ok':True}
        # The entire replace (including token revocation) rolls back if any resource is already assigned.
        conn.execute('UPDATE bus_assignments SET ended_at=now() WHERE bus_id=%s AND ended_at IS NULL',(id,))
        if data.driver_id or data.device_id:
            try:
                conn.execute('INSERT INTO bus_assignments(id,bus_id,driver_id,device_id,assigned_by) VALUES(%s,%s,%s,%s,%s)',
                    (uuid.uuid4(),id,data.driver_id,data.device_id,user['id']))
            except UniqueViolation: raise HTTPException(409,'Driver or device is already assigned to another bus')
        if not old or old['device_id']!=data.device_id:
            if old: invalidate(conn,old['device_id'])
            invalidate(conn,data.device_id)
        audit(conn,user['id'],'bus.assignment_changed',{'bus_id':str(id),'driver_id':str(data.driver_id) if data.driver_id else None,'device_id':str(data.device_id) if data.device_id else None})
    return {'ok':True}

@router.get('/fleet/buses/{id}/history')
def history(id:uuid.UUID,workspace:str|None=None,limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        record(conn,'buses',id)
        return conn.execute('''SELECT a.id,a.started_at,a.ended_at,a.assigned_by,d.name AS driver_name,v.name AS device_name
            FROM bus_assignments a LEFT JOIN drivers d ON d.id=a.driver_id LEFT JOIN devices v ON v.id=a.device_id
            WHERE a.bus_id=%s ORDER BY a.started_at DESC,a.id LIMIT %s OFFSET %s''',(id,limit,offset)).fetchall()

@router.post('/fleet/devices/{id}/activation')
def issue_activation(id:uuid.UUID,response:Response,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,code):
        device=record(conn,'devices',id)
        if not device['active']: raise HTTPException(409,'Device is inactive')
        if not conn.execute('SELECT 1 FROM bus_assignments WHERE device_id=%s AND ended_at IS NULL',(id,)).fetchone(): raise HTTPException(409,'Assign the device to a bus first')
        invalidate(conn,id)
        secret=issue_pairing_otp(code,id) if device['platform']=='android' else secrets.token_hex(6).upper()
        expires=datetime.now(timezone.utc)+timedelta(minutes=10)
        conn.execute('UPDATE devices SET activation_hash=%s,activation_expires_at=%s WHERE id=%s',(challenge_digest(id,secret),expires,id))
        audit(conn,user['id'],'device.activation_issued',{'device_id':str(id)})
    response.headers['Cache-Control']='no-store'
    return {'workspace':code,'device_id':id,'activation_code':secret,'expires_at':expires}

class IPhoneTestProvision(BaseModel):
    bus_id: uuid.UUID|None=None
    create_test_bus: bool=False
    name: str = Field(min_length=2,max_length=100)

@router.post('/fleet/iphone-test/provision',status_code=201)
def provision_iphone_test(data:IPhoneTestProvision,response:Response,workspace:str|None=None,user=Depends(principal)):
    """Create, assign and issue the one-time key in one tenant transaction."""
    with fleet_scope(user,workspace,True) as (conn,code):
        if data.create_test_bus==bool(data.bus_id):
            raise HTTPException(422,'Choose an available bus or create a separate test bus')
        if data.create_test_bus:
            bus_id=uuid.uuid4(); registration='IPHTEST'+bus_id.hex[:12].upper()
            conn.execute('''INSERT INTO buses(id,name,registration,capacity,status)
                VALUES(%s,'iPhone pilot test bus',%s,40,'active')''',(bus_id,registration))
            bus={'id':bus_id,'registration':registration,'status':'active'}
        else:
            bus=conn.execute('SELECT * FROM buses WHERE id=%s FOR UPDATE',(data.bus_id,)).fetchone()
            if not bus: raise HTTPException(404,'Bus not found')
            if bus['status']!='active': raise HTTPException(409,'Bus must be active')
        assignment=conn.execute('SELECT * FROM bus_assignments WHERE bus_id=%s AND ended_at IS NULL FOR UPDATE',(bus['id'],)).fetchone()
        if assignment and assignment['device_id']:
            raise HTTPException(409,'This bus already has a device. Choose an unassigned bus.')
        id=uuid.uuid4(); serial=generate_device_serial(conn)
        secret=secrets.token_hex(6).upper(); expires=datetime.now(timezone.utc)+timedelta(minutes=10)
        conn.execute('''INSERT INTO devices(id,name,serial_number,active,platform,activation_hash,activation_expires_at)
            VALUES(%s,%s,%s,true,'iphone_web',%s,%s)''',(id,data.name.strip(),serial,challenge_digest(id,secret),expires))
        if assignment:
            conn.execute('UPDATE bus_assignments SET ended_at=now() WHERE id=%s',(assignment['id'],))
        conn.execute('''INSERT INTO bus_assignments(id,bus_id,driver_id,device_id,assigned_by)
            VALUES(%s,%s,%s,%s,%s)''',(uuid.uuid4(),bus['id'],assignment['driver_id'] if assignment else None,id,user['id']))
        audit(conn,user['id'],'device.iphone_test_provisioned',{'device_id':str(id),'bus_id':str(bus['id'])})
    response.headers['Cache-Control']='no-store'
    return {'workspace':code,'device_id':id,'activation_code':secret,'expires_at':expires,'bus_registration':bus['registration']}

@router.post('/fleet/devices/{id}/revoke')
def revoke_device(id:uuid.UUID,workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace,True) as (conn,_):
        record(conn,'devices',id); invalidate(conn,id)
        audit(conn,user['id'],'device.revoked',{'device_id':str(id)})
    return {'ok':True}

class Activate(BaseModel):
    workspace: str = Field(pattern=r'^[a-z][a-z0-9-]{2,39}$')
    device_id: uuid.UUID
    activation_code: str = Field(min_length=1,max_length=100)
    platform: Literal['android','linux','iphone_web']='android'

class ActivateOtp(BaseModel):
    otp: str = Field(pattern=r'^[0-9]{8}$')

@router.post('/device/activate-otp')
def activate_otp(data:ActivateOtp,request:Request,response:Response):
    rate_limit('device-otp-ip:'+request.client.host,30,300)
    rate_limit('device-otp-code:'+digest(data.otp),5,300)
    mapping=Redis.from_url(settings().redis_url).get('device-pair:'+challenge_digest('device-pair',data.otp))
    if not mapping: raise HTTPException(401,'Invalid or expired pairing OTP')
    try:
        workspace,device_id=mapping.decode().split(':',1)
        activation=Activate(workspace=workspace,device_id=uuid.UUID(device_id),activation_code=data.otp,platform='android')
    except (ValueError,UnicodeDecodeError):
        raise HTTPException(401,'Invalid or expired pairing OTP')
    result=activate(activation,request,response)
    Redis.from_url(settings().redis_url).delete('device-pair:'+challenge_digest('device-pair',data.otp))
    return result

@router.post('/device/activate')
def activate(data:Activate,request:Request,response:Response):
    rate_limit('device-activate-ip:'+request.client.host,30)
    if data.workspace=='platform': raise HTTPException(401,'Invalid activation')
    with scope(data.workspace) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(3001)')
        row=conn.execute('SELECT * FROM devices WHERE id=%s FOR UPDATE',(data.device_id,)).fetchone()
        if not row or row['platform']!=data.platform or not row['active'] or not row['activation_hash'] or row['activation_attempts']>=5 or row['activation_expires_at']<=datetime.now(timezone.utc): raise HTTPException(401,'Invalid or expired activation')
        conn.execute('UPDATE devices SET activation_attempts=activation_attempts+1 WHERE id=%s',(data.device_id,))
        if not secrets.compare_digest(row['activation_hash'],challenge_digest(data.device_id,data.activation_code.strip().upper())):
            conn.commit(); raise HTTPException(401,'Invalid or expired activation')
        assignment=conn.execute('SELECT bus_id FROM bus_assignments WHERE device_id=%s AND ended_at IS NULL',(data.device_id,)).fetchone()
        if not assignment: raise HTTPException(401,'Device is not assigned')
        secret=secrets.token_urlsafe(48); token=data.workspace+':'+str(data.device_id)+':'+secret
        # A paired bus computer must survive long shutdowns without another OTP.
        # Access remains scoped to this device and can be revoked by its administrator.
        conn.execute('''UPDATE devices SET token_hash=%s,token_expires_at=NULL,activation_hash=NULL,
            activation_expires_at=NULL WHERE id=%s''',(digest(token),data.device_id))
        audit(conn,None,'device.activated',{'device_id':str(data.device_id)})
    response.headers['Cache-Control']='no-store'
    return {'access_token':token,'token_type':'Bearer','expires_at':None,'device_id':data.device_id,'bus_id':assignment['bus_id']}

@contextmanager
def device_scope(request):
    header=request.headers.get('authorization','')
    parts=header.removeprefix('Bearer ').split(':')
    if not header.startswith('Bearer ') or len(parts)!=3 or parts[0]=='platform': raise HTTPException(401,'Device authentication required')
    code,id,_=parts
    try: id=uuid.UUID(id)
    except ValueError: raise HTTPException(401,'Invalid device credential')
    with scope(code) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(3001)')
        row=conn.execute('''SELECT v.*,a.bus_id,b.name AS bus_name,b.registration FROM devices v
            JOIN bus_assignments a ON a.device_id=v.id AND a.ended_at IS NULL
            JOIN buses b ON b.id=a.bus_id WHERE v.id=%s AND v.active AND b.status='active'
            AND v.token_hash=%s AND (v.token_expires_at IS NULL OR v.token_expires_at>now())''',(id,digest(header[7:]))).fetchone()
        if not row: raise HTTPException(401,'Invalid or revoked device credential')
        # Migrate valid 90-day credentials on their next request. Expired or
        # revoked credentials never reach this point and still require pairing.
        if row['token_expires_at'] is not None:
            conn.execute('UPDATE devices SET token_expires_at=NULL WHERE id=%s AND token_hash=%s',
                         (id,digest(header[7:])))
        yield conn,row,code

@router.get('/device/me')
def device_me(request:Request):
    with device_scope(request) as (conn,row,code):
        sequence=conn.execute('SELECT COALESCE(max(sequence),0) AS value FROM device_locations WHERE device_id=%s',(row['id'],)).fetchone()['value']
        return {'workspace':code,'device_id':row['id'],'platform':row['platform'],'name':row['name'],'bus_id':row['bus_id'],'bus_name':row['bus_name'],'registration':row['registration'],'last_sequence':sequence}

class Heartbeat(BaseModel):
    battery_percent: int|None = Field(default=None,ge=0,le=100)
    gps_enabled: bool
    app_version: str = Field(min_length=1,max_length=40)

@router.post('/device/heartbeat')
def heartbeat(data:Heartbeat,request:Request):
    rate_limit('device-heartbeat:'+digest(request.headers.get('authorization','')),30,60)
    with device_scope(request) as (conn,row,_):
        conn.execute('UPDATE devices SET last_seen_at=now(),battery_percent=%s,gps_enabled=%s,app_version=%s WHERE id=%s',
            (data.battery_percent,data.gps_enabled,data.app_version,row['id']))
    return {'ok':True,'server_time':datetime.now(timezone.utc)}

@router.get('/device/announcement-settings')
def device_announcement_settings(request:Request):
    with device_scope(request) as (conn,_,_):
        row=conn.execute("SELECT value FROM settings WHERE key='announcements'").fetchone()
        return {'languages':row['value'].get('languages',['en','hi','mr','gu']) if row else ['en','hi','mr','gu']}

@router.get('/device/commands')
def device_commands(request:Request):
    with device_scope(request) as (conn,row,_):
        return conn.execute("SELECT id,kind,payload FROM device_commands WHERE device_id=%s AND status='pending' AND expires_at>now() ORDER BY created_at LIMIT 5",(row['id'],)).fetchall()

class CommandResult(BaseModel):
    status: Literal['done','failed']
    result: str = Field(max_length=300,default='')

@router.post('/device/commands/{id}/ack')
def ack_device_command(id:uuid.UUID,data:CommandResult,request:Request):
    with device_scope(request) as (conn,row,_):
        updated=conn.execute("UPDATE device_commands SET status=%s,result=%s,handled_at=now() WHERE id=%s AND device_id=%s AND status='pending' AND expires_at>now() RETURNING id",
            (data.status,data.result,id,row['id'])).fetchone()
        if not updated: raise HTTPException(404,'Command not found or expired')
    return {'ok':True}

class DeviceDeactivation(BaseModel):
    password: str = Field(min_length=1,max_length=128)

@router.post('/device/deactivate')
def deactivate_device(data:DeviceDeactivation,request:Request):
    rate_limit('device-deactivate:'+digest(request.headers.get('authorization','')),5,3600)
    with device_scope(request) as (conn,row,_):
        saved=conn.execute("SELECT value FROM settings WHERE key='device_deactivation_password'").fetchone()
        encoded=saved['value'].get('hash') if saved else None
        if not hasher.verify(data.password,encoded or DUMMY) or not encoded:
            audit(conn,None,'device.deactivation_denied',{'device_id':str(row['id'])})
            raise HTTPException(403,'Incorrect deactivation password')
        active_trips=conn.execute('UPDATE device_trips SET ended_at=now() WHERE device_id=%s AND ended_at IS NULL RETURNING id,ended_at',(row['id'],)).fetchall()
        if active_trips:
            from .trips import notify_trip_change
            for trip in active_trips:
                audit(conn,None,'device.trip_ended',{'trip_id':str(trip['id']),'device_id':str(row['id']),'reason':'admin_deactivation'})
                notify_trip_change(conn,trip['id'],'end',trip['ended_at'])
        invalidate(conn,row['id'])
        audit(conn,None,'device.deactivated',{'device_id':str(row['id'])})
    return {'ok':True}

class LocationEvent(BaseModel):
    id: uuid.UUID
    trip_id: uuid.UUID|None=None
    sequence: int = Field(gt=0)
    recorded_at: AwareDatetime
    latitude: float = Field(ge=-90,le=90)
    longitude: float = Field(ge=-180,le=180)
    accuracy_m: float = Field(ge=0,le=500)
    speed_mps: float = Field(ge=0,le=100)

class LocationBatch(BaseModel):
    events: list[LocationEvent] = Field(min_length=1,max_length=100)

@router.post('/device/locations')
def ingest_locations(data:LocationBatch,request:Request):
    rate_limit('device-locations:'+digest(request.headers.get('authorization','')),60,60)
    with device_scope(request) as (conn,row,code):
        accepted=0
        for event in data.events:
            if event.recorded_at>datetime.now(timezone.utc)+timedelta(minutes=5) or event.recorded_at<datetime.now(timezone.utc)-timedelta(days=30):
                raise HTTPException(422,'Location timestamp is outside the allowed range')
            if event.trip_id:
                trip=conn.execute('SELECT started_at,ended_at FROM device_trips WHERE id=%s AND device_id=%s',
                    (event.trip_id,row['id'])).fetchone()
                if not trip or event.recorded_at<trip['started_at']-timedelta(minutes=2) or (trip['ended_at'] and event.recorded_at>trip['ended_at']+timedelta(minutes=2)):
                    raise HTTPException(422,'Location is outside this device trip')
            inserted=conn.execute('''INSERT INTO device_locations(id,device_id,sequence,recorded_at,latitude,longitude,
                accuracy_m,speed_mps,location,trip_id) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s)
                ON CONFLICT DO NOTHING RETURNING id''',(event.id,row['id'],event.sequence,event.recorded_at,
                event.latitude,event.longitude,event.accuracy_m,event.speed_mps,event.longitude,event.latitude,event.trip_id)).fetchone()
            accepted+=bool(inserted)
        audit(conn,None,'device.locations_received',{'device_id':str(row['id']),'accepted':accepted})
        latest=conn.execute('''SELECT d.id AS device_id,d.name,d.platform,b.registration,l.latitude,l.longitude,
            l.accuracy_m,l.speed_mps,l.recorded_at,l.received_at FROM devices d
            JOIN bus_assignments a ON a.device_id=d.id AND a.ended_at IS NULL JOIN buses b ON b.id=a.bus_id
            JOIN device_locations l ON l.device_id=d.id WHERE d.id=%s
            ORDER BY l.recorded_at DESC LIMIT 1''',(row['id'],)).fetchone() if accepted else None
    if latest:
        try:
            Redis.from_url(settings().redis_url).publish('tracking:'+code,json.dumps({'type':'location','location':jsonable_encoder(latest)}))
        except RedisError:
            # The persisted GPS fix remains available through the snapshot/polling endpoint.
            pass
    return {'accepted':accepted,'duplicates':len(data.events)-accepted}

@router.get('/fleet/locations')
def latest_locations(workspace:str|None=None,user=Depends(principal)):
    require(user,'tracking.read')
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT DISTINCT ON (d.id) d.id AS device_id,d.name,d.platform,b.registration,
            l.latitude,l.longitude,l.accuracy_m,l.speed_mps,l.recorded_at,l.received_at
            FROM devices d JOIN bus_assignments a ON a.device_id=d.id AND a.ended_at IS NULL
            JOIN buses b ON b.id=a.bus_id LEFT JOIN device_locations l ON l.device_id=d.id
            WHERE d.active ORDER BY d.id,l.recorded_at DESC''').fetchall()

@router.get('/fleet/live-routes')
def live_routes(workspace:str|None=None,user=Depends(principal)):
    """Show the bus's assigned stops even before GPS resolves its travel direction."""
    from .routes import direction_rows
    require(user,'tracking.read')
    with fleet_scope(user,workspace) as (conn,_):
        trips=conn.execute('''SELECT t.id AS trip_id,t.device_id,t.bus_id,t.direction,t.started_at,
            r.name AS route_name,r.code AS route_code,b.registration AS bus_registration,
            t.route_version_id
            FROM device_trips t JOIN routes r ON r.id=t.route_id
            JOIN buses b ON b.id=t.bus_id WHERE t.ended_at IS NULL
            ORDER BY t.started_at DESC''').fetchall()
        pending=conn.execute('''SELECT NULL::uuid AS trip_id,a.device_id,b.id AS bus_id,'auto'::text AS direction,
            NULL::timestamptz AS started_at,r.name AS route_name,r.code AS route_code,
            b.registration AS bus_registration,v.id AS route_version_id
            FROM buses b JOIN routes r ON r.id=b.route_id AND r.status='active'
            JOIN route_versions v ON v.route_id=r.id AND v.active
            JOIN bus_assignments a ON a.bus_id=b.id AND a.ended_at IS NULL AND a.device_id IS NOT NULL
            WHERE NOT EXISTS (SELECT 1 FROM device_trips t WHERE t.bus_id=b.id AND t.ended_at IS NULL)''').fetchall()
        trips+=pending
        if not trips:return []
        stops=conn.execute('''SELECT rs.route_version_id,rs.direction,rs.sequence,rs.stop_id AS id,
            rs.name,rs.latitude,rs.longitude FROM route_stops rs
            WHERE rs.route_version_id=ANY(%s) ORDER BY rs.route_version_id,rs.direction,rs.sequence''',
            (list({trip['route_version_id'] for trip in trips}),)).fetchall()
        return [{**trip,'stops':direction_rows(
            [stop for stop in stops if stop['route_version_id']==trip['route_version_id']],
            'up' if trip['direction']=='auto' else trip['direction'])}
            for trip in trips]

@router.get('/fleet/map-stops')
def map_stops(workspace:str|None=None,limit:int=Query(500,ge=1,le=500),
              offset:int=Query(0,ge=0),user=Depends(principal)):
    """Paginated company stop catalogue for interactive fleet maps."""
    require(user,'tracking.read')
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT id,name,latitude,longitude FROM stops WHERE active
            ORDER BY name,id LIMIT %s OFFSET %s''',(limit,offset)).fetchall()

@router.get('/fleet/summary')
def summary(workspace:str|None=None,user=Depends(principal)):
    with fleet_scope(user,workspace) as (conn,_):
        return {**{table:conn.execute(sql.SQL('SELECT count(*) AS n FROM {}').format(sql.Identifier(table))+
            (sql.SQL(' WHERE deleted_at IS NULL') if table=='devices' else sql.SQL(''))).fetchone()['n'] for table in ('buses','drivers','devices')},
            'assigned_buses':conn.execute('SELECT count(*) AS n FROM bus_assignments WHERE ended_at IS NULL').fetchone()['n'],
            'online_devices':conn.execute("SELECT count(*) AS n FROM devices WHERE active AND token_hash IS NOT NULL AND (token_expires_at IS NULL OR token_expires_at>now()) AND last_seen_at>now()-interval '90 seconds'").fetchone()['n']}
