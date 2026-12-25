"""Idempotent device trip synchronization and tenant-scoped trip history."""
import uuid
import csv,io
from datetime import datetime,timezone,timedelta
from typing import Literal
from fastapi import APIRouter,Depends,HTTPException,Query,Request,Response
from pydantic import BaseModel,AwareDatetime,Field,field_validator
from .fleet import device_scope,fleet_scope
from .security import principal,require,audit,rate_limit,digest
from .reports import csv_cell
from .administration import locked_actor
from .db import master
from .mail import enqueue_mail
from . import email_templates
from .routes import direction_rows

router=APIRouter()

def notify_trip_change(conn,trip_id,kind,occurred_at):
    """Queue one opt-in email per trip transition inside the trip transaction."""
    if not conn.execute("SELECT 1 FROM settings WHERE key='smtp'").fetchone(): return
    trip=conn.execute('''SELECT b.registration,r.name AS route_name,t.direction FROM device_trips t
        JOIN buses b ON b.id=t.bus_id JOIN routes r ON r.id=t.route_id WHERE t.id=%s''',(trip_id,)).fetchone()
    recipients=conn.execute('''SELECT u.email FROM users u JOIN roles role ON role.id=u.role_id
        JOIN settings p ON p.key='notifications:' || u.id::text
        WHERE u.active AND role.permissions @> ARRAY['notifications.read']::text[]
          AND p.value->>'email_notifications'='true' AND p.value->>'trip_alerts'='true' ''').fetchall()
    action='started' if kind=='start' else 'ended'
    for recipient in recipients:
        draft=email_templates.trip_status(trip['registration'],trip['route_name'],trip['direction'],action,occurred_at)
        enqueue_mail(conn,recipient['email'],draft.subject,draft.body,'trip_'+action,1440)

class TripSync(BaseModel):
    id:uuid.UUID
    route_id:uuid.UUID
    route_version_id:uuid.UUID
    direction:Literal['up','down']
    started_at:AwareDatetime
    ended_at:AwareDatetime|None=None

class AnnouncementEvent(BaseModel):
    trip_id:uuid.UUID
    stop_id:uuid.UUID
    status:Literal['queued','played','failed']='queued'
    languages:list[Literal['en','hi','mr','gu']]=Field(min_length=1,max_length=4)
    eta_seconds:float|None=Field(default=None,ge=0,le=120)
    occurred_at:AwareDatetime
    detail:str=Field(default='',max_length=240)
    @field_validator('languages')
    @classmethod
    def unique_languages(cls,value):
        if len(value)!=len(set(value)): raise ValueError('Languages must be unique')
        return value

@router.put('/device/announcements/{event_id}')
def record_announcement(event_id:uuid.UUID,data:AnnouncementEvent,request:Request):
    rate_limit('device-announcement:'+digest(request.headers.get('authorization','')),120,60)
    now=datetime.now(timezone.utc)
    if data.occurred_at<now-timedelta(days=30) or data.occurred_at>now+timedelta(minutes=5):
        raise HTTPException(422,'Announcement time is outside the allowed range')
    with device_scope(request) as (conn,device,_):
        trip=conn.execute('''SELECT id,route_version_id,direction FROM device_trips
          WHERE id=%s AND device_id=%s''',(data.trip_id,device['id'])).fetchone()
        if not trip: raise HTTPException(404,'Trip not found for this device')
        route_stops=conn.execute('''SELECT direction,sequence,stop_id AS id FROM route_stops
            WHERE route_version_id=%s ORDER BY direction,sequence''',(trip['route_version_id'],)).fetchall()
        if data.stop_id not in {row['id'] for row in direction_rows(route_stops,trip['direction'])}:
            raise HTTPException(422,'Stop is not on this trip direction')
        existing=conn.execute('SELECT * FROM announcement_events WHERE id=%s FOR UPDATE',(event_id,)).fetchone()
        if existing:
            if existing['id']!=event_id or existing['device_id']!=device['id'] or existing['trip_id']!=data.trip_id or existing['stop_id']!=data.stop_id:
                raise HTTPException(409,'Announcement event ID or stop already belongs to another event')
            if existing['status']=='queued' and data.status in ('played','failed'):
                conn.execute('UPDATE announcement_events SET status=%s,detail=%s,reported_at=now() WHERE id=%s',
                             (data.status,data.detail,event_id))
            return {'id':event_id,'status':data.status if existing['status']=='queued' else existing['status']}
        # A bus can revisit the same stop on one trip. Reject only GPS-jitter duplicates,
        # while preserving event-id idempotency and allowing a later genuine visit.
        duplicate=conn.execute('''SELECT id FROM announcement_events
          WHERE trip_id=%s AND stop_id=%s AND occurred_at BETWEEN %s - interval '45 seconds' AND %s + interval '45 seconds'
          LIMIT 1''',(data.trip_id,data.stop_id,data.occurred_at,data.occurred_at)).fetchone()
        if duplicate: raise HTTPException(409,'Stop announcement was already reported for this visit')
        conn.execute('''INSERT INTO announcement_events(id,device_id,trip_id,stop_id,direction,status,languages,eta_seconds,occurred_at,detail)
          VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',(event_id,device['id'],data.trip_id,data.stop_id,trip['direction'],
             data.status,data.languages,data.eta_seconds,data.occurred_at,data.detail))
    return {'id':event_id,'status':data.status}

@router.get('/reports/announcements')
def announcement_report(workspace:str|None=None,limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'reports.read')
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''SELECT e.id,e.trip_id,e.direction,e.status,e.languages,e.eta_seconds,e.occurred_at,e.reported_at,e.detail,
          s.name AS stop_name,d.name AS device_name,b.registration AS bus_registration,r.name AS route_name,
          gps.recorded_at AS gps_at,gps.latitude AS gps_latitude,gps.longitude AS gps_longitude
          FROM announcement_events e JOIN stops s ON s.id=e.stop_id JOIN devices d ON d.id=e.device_id
          JOIN device_trips t ON t.id=e.trip_id JOIN buses b ON b.id=t.bus_id JOIN routes r ON r.id=t.route_id
          LEFT JOIN LATERAL (SELECT recorded_at,latitude,longitude FROM device_locations
             WHERE trip_id=e.trip_id ORDER BY abs(extract(epoch FROM recorded_at-e.occurred_at)) LIMIT 1) gps ON true
          ORDER BY e.occurred_at DESC,e.id DESC LIMIT %s OFFSET %s''',(limit,offset)).fetchall()

@router.get('/device/trips/active')
def active_device_trip(request:Request):
    with device_scope(request) as (conn,device,_):
        trip=conn.execute('''SELECT t.id,t.route_id,t.route_version_id,t.direction,t.started_at,r.name AS route_name,r.code AS route_code
            FROM device_trips t JOIN routes r ON r.id=t.route_id
            WHERE t.device_id=%s AND t.ended_at IS NULL LIMIT 1''',(device['id'],)).fetchone()
        if not trip:return {'trip':None}
        stops=conn.execute('''SELECT direction,sequence,stop_id AS id,name,name_hi,name_mr,name_gu,latitude,longitude
            FROM route_stops WHERE route_version_id=%s ORDER BY direction,sequence''',(trip['route_version_id'],)).fetchall()
        settings=conn.execute("SELECT value FROM settings WHERE key='announcements'").fetchone()
        return {'trip':trip,'stops':direction_rows(stops,trip['direction']),
            'announcement_languages':settings['value'].get('languages',['en','hi','mr','gu']) if settings else ['en','hi','mr','gu']}

@router.put('/device/trips/{trip_id}')
def sync_trip(trip_id:uuid.UUID,data:TripSync,request:Request):
    rate_limit('device-trip:'+digest(request.headers.get('authorization','')),60,60)
    if trip_id!=data.id: raise HTTPException(422,'Trip ID mismatch')
    now=datetime.now(timezone.utc)
    if data.started_at<now-timedelta(days=30) or data.started_at>now+timedelta(minutes=5) or (data.ended_at and (data.ended_at<data.started_at or data.ended_at>now+timedelta(minutes=5))):
        raise HTTPException(422,'Trip time is outside the allowed range')
    with device_scope(request) as (conn,device,_):
        existing=conn.execute('SELECT * FROM device_trips WHERE id=%s FOR UPDATE',(trip_id,)).fetchone()
        assigned=conn.execute('SELECT route_id FROM buses WHERE id=%s',(device['bus_id'],)).fetchone()
        if not existing and (not assigned or assigned['route_id']!=data.route_id):
            raise HTTPException(409,'Assign this route to the bus before starting a trip')
        if existing:
            if (existing['device_id']!=device['id'] or existing['bus_id']!=device['bus_id'] or
                existing['route_id']!=data.route_id or existing['route_version_id']!=data.route_version_id or
                existing['direction']!=data.direction or existing['started_at']!=data.started_at or
                (existing['ended_at'] and data.ended_at and existing['ended_at']!=data.ended_at)):
                raise HTTPException(409,'Trip ID belongs to different trip data')
            if existing['ended_at'] and not data.ended_at: return {'id':trip_id,'status':'ended'}
            if data.ended_at and not existing['ended_at']:
                conn.execute('UPDATE device_trips SET ended_at=%s WHERE id=%s',(data.ended_at,trip_id))
                audit(conn,None,'device.trip_ended',{'trip_id':str(trip_id),'device_id':str(device['id'])})
                notify_trip_change(conn,trip_id,'end',data.ended_at)
        else:
            version=conn.execute('''SELECT count(*) FILTER (WHERE s.direction='up') AS up_count,
                count(*) FILTER (WHERE s.direction='down') AS down_count
                FROM route_versions v JOIN routes r ON r.id=v.route_id
                LEFT JOIN route_stops s ON s.route_version_id=v.id
                WHERE r.id=%s AND v.id=%s GROUP BY v.id''',
                (data.route_id,data.route_version_id)).fetchone()
            count=(version['up_count'] if data.direction=='up' or version['down_count']==0
                   else version['down_count']) if version else 0
            if count<2: raise HTTPException(422,'Route version needs at least two stops in this direction')
            if conn.execute('SELECT 1 FROM device_trips WHERE device_id=%s AND ended_at IS NULL',(device['id'],)).fetchone():
                raise HTTPException(409,'End the current trip first')
            conn.execute('''INSERT INTO device_trips(id,device_id,bus_id,route_id,route_version_id,direction,started_at,ended_at)
                VALUES(%s,%s,%s,%s,%s,%s,%s,%s)''',(trip_id,device['id'],device['bus_id'],data.route_id,
                data.route_version_id,data.direction,data.started_at,data.ended_at))
            audit(conn,None,'device.trip_started',{'trip_id':str(trip_id),'device_id':str(device['id'])})
            notify_trip_change(conn,trip_id,'start',data.started_at)
            if data.ended_at:
                audit(conn,None,'device.trip_ended',{'trip_id':str(trip_id),'device_id':str(device['id'])})
                notify_trip_change(conn,trip_id,'end',data.ended_at)
    return {'id':trip_id,'status':'ended' if data.ended_at else 'active'}

def trip_rows(conn,device_id,limit,offset):
    return conn.execute('''SELECT t.id,t.device_id,d.name AS device_name,t.bus_id,b.registration AS bus_registration,
            t.route_id,r.name AS route_name,r.code AS route_code,t.route_version_id,t.direction,t.started_at,t.ended_at,
            (t.ended_at IS NULL AND t.started_at<now()-interval '10 minutes'
             AND (d.token_hash IS NULL OR NOT d.active)
             AND (d.last_seen_at IS NULL OR d.last_seen_at<now()-interval '10 minutes')) AS can_close_stale,
            (t.ended_at IS NULL AND (d.last_seen_at IS NULL OR d.last_seen_at<now()-interval '90 seconds')) AS device_offline,
            count(l.id) AS gps_points FROM device_trips t JOIN devices d ON d.id=t.device_id
            JOIN buses b ON b.id=t.bus_id JOIN routes r ON r.id=t.route_id
            LEFT JOIN device_locations l ON l.trip_id=t.id
            WHERE (%s::uuid IS NULL OR t.device_id=%s) GROUP BY t.id,d.id,b.registration,r.name,r.code
            ORDER BY t.started_at DESC,t.id DESC LIMIT %s OFFSET %s''',(device_id,device_id,limit,offset)).fetchall()

class CloseStaleTrip(BaseModel):
    reason:str=Field(min_length=8,max_length=240)

@router.post('/trips/{trip_id}/close-stale')
def close_stale_trip(trip_id:uuid.UUID,data:CloseStaleTrip,workspace:str|None=None,user=Depends(principal)):
    require(user,'trips.write')
    if user['code']=='platform':
        with master() as control: locked_actor(control,user,'trips.write')
    with fleet_scope(user,workspace,True) as (conn,_):
        if user['code']!='platform': locked_actor(conn,user,'trips.write')
        row=conn.execute('''SELECT t.id,t.started_at,t.ended_at,d.token_hash,d.active,d.last_seen_at
          FROM device_trips t JOIN devices d ON d.id=t.device_id WHERE t.id=%s FOR UPDATE OF t''',(trip_id,)).fetchone()
        if not row: raise HTTPException(404,'Trip not found in this company')
        if row['ended_at']: raise HTTPException(409,'Trip is already ended')
        if (row['started_at']>datetime.now(timezone.utc)-timedelta(minutes=10) or
            (row['token_hash'] is not None and row['active']) or
            (row['last_seen_at'] and row['last_seen_at']>datetime.now(timezone.utc)-timedelta(minutes=10))):
            raise HTTPException(409,'Revoke device access and wait until it is offline for 10 minutes before closing this trip')
        conn.execute('UPDATE device_trips SET ended_at=now() WHERE id=%s',(trip_id,))
        conn.execute('DELETE FROM device_alert_state WHERE trip_id=%s',(trip_id,))
        audit(conn,user['id'],'trip.closed_stale',{'trip_id':str(trip_id),'reason':data.reason.strip()})
    return {'ok':True}

@router.get('/reports/trips')
def trip_report(workspace:str|None=None,device_id:uuid.UUID|None=None,
                limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'reports.read')
    with fleet_scope(user,workspace) as (conn,_): return trip_rows(conn,device_id,limit,offset)

@router.get('/reports/trips/daily')
def daily_trips(workspace:str|None=None,days:int=Query(7,ge=1,le=31),user=Depends(principal)):
    """Started trips for each India-local day, oldest first; days without trips are zero."""
    require(user,'reports.read')
    with fleet_scope(user,workspace) as (conn,_):
        return conn.execute('''WITH today AS (SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date AS d)
            SELECT day::date::text AS day,
              count(t.id) FILTER (WHERE t.direction='up') AS up,
              count(t.id) FILTER (WHERE t.direction='down') AS down
            FROM today CROSS JOIN generate_series((today.d-(%s-1))::timestamp,today.d::timestamp,interval '1 day') AS day
            LEFT JOIN device_trips t ON t.started_at>=(day AT TIME ZONE 'Asia/Kolkata')
              AND t.started_at<((day+interval '1 day') AT TIME ZONE 'Asia/Kolkata')
            GROUP BY day ORDER BY day''',(days,)).fetchall()

@router.get('/reports/trips.csv')
def trip_csv(workspace:str|None=None,device_id:uuid.UUID|None=None,
             limit:int=Query(5000,ge=1,le=5000),user=Depends(principal)):
    require(user,'reports.export')
    with fleet_scope(user,workspace) as (conn,_): rows=trip_rows(conn,device_id,limit,0)
    columns=('id','device_id','device_name','bus_id','bus_registration','route_id','route_name','route_code',
             'route_version_id','direction','started_at','ended_at','gps_points')
    stream=io.StringIO(newline='');writer=csv.writer(stream);writer.writerow(columns)
    for row in rows: writer.writerow([csv_cell(row[key]) if key in ('device_name','bus_registration','route_name','route_code') else row[key] for key in columns])
    return Response(stream.getvalue(),media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="gm-smartbus-trips.csv"','Cache-Control':'no-store'})
