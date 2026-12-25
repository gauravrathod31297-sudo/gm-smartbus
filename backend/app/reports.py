"""Bounded, tenant-scoped operational reports."""
import csv
import io
import uuid
from datetime import datetime,timedelta,timezone
from fastapi import APIRouter,Depends,HTTPException,Query,Response
from .fleet import fleet_scope
from .security import principal,require

router=APIRouter()

def report_window(start:datetime|None,end:datetime|None):
    now=datetime.now(timezone.utc)
    end=end or now
    start=start or end-timedelta(days=7)
    if start.tzinfo is None or end.tzinfo is None or start>=end or end-start>timedelta(days=31) or end>now+timedelta(minutes=5):
        raise HTTPException(422,'Choose a valid date range of at most 31 days')
    return start,end

def gps_rows(conn,start,end,device_id,limit,offset):
    return conn.execute('''SELECT l.id,l.device_id,l.trip_id,d.name AS device_name,d.platform,b.registration AS bus_registration,
        l.recorded_at,l.received_at,l.latitude,l.longitude,l.accuracy_m,l.speed_mps
        FROM device_locations l JOIN devices d ON d.id=l.device_id
        LEFT JOIN LATERAL (SELECT bus_id FROM bus_assignments a WHERE a.device_id=l.device_id
            AND a.started_at<=l.recorded_at AND (a.ended_at IS NULL OR a.ended_at>l.recorded_at)
            ORDER BY a.started_at DESC LIMIT 1) assignment ON true
        LEFT JOIN buses b ON b.id=assignment.bus_id
        WHERE l.recorded_at>=%s AND l.recorded_at<%s AND (%s::uuid IS NULL OR l.device_id=%s)
        ORDER BY l.recorded_at DESC,l.id DESC LIMIT %s OFFSET %s''',
        (start,end,device_id,device_id,limit,offset)).fetchall()

def csv_cell(value):
    text='' if value is None else str(value)
    return "'"+text if text.lstrip().startswith(('=','+','-','@','\t','\r','\n')) else text

def device_event_rows(conn,start,end,limit,offset):
    return conn.execute('''SELECT e.id,e.kind,e.occurred_at,e.trip_id,d.name AS device_name,
        b.registration AS bus_registration FROM device_events e
        JOIN devices d ON d.id=e.device_id
        LEFT JOIN device_trips t ON t.id=e.trip_id
        LEFT JOIN buses b ON b.id=t.bus_id
        WHERE e.occurred_at>=%s AND e.occurred_at<%s
        ORDER BY e.occurred_at DESC,e.id DESC LIMIT %s OFFSET %s''',(start,end,limit,offset)).fetchall()

@router.get('/reports/device-events')
def device_events_report(workspace:str|None=None,from_at:datetime|None=None,to_at:datetime|None=None,
                         limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'reports.read')
    start,end=report_window(from_at,to_at)
    with fleet_scope(user,workspace) as (conn,_):
        return device_event_rows(conn,start,end,limit,offset)

@router.get('/reports/device-events.csv')
def device_events_csv(workspace:str|None=None,from_at:datetime|None=None,to_at:datetime|None=None,
                      limit:int=Query(5000,ge=1,le=5000),user=Depends(principal)):
    require(user,'reports.export')
    start,end=report_window(from_at,to_at)
    with fleet_scope(user,workspace) as (conn,_):
        rows=device_event_rows(conn,start,end,limit,0)
    stream=io.StringIO(newline='');writer=csv.writer(stream)
    columns=('id','kind','occurred_at','trip_id','device_name','bus_registration')
    writer.writerow(columns)
    for row in rows:writer.writerow([csv_cell(row[column]) if column in ('device_name','bus_registration') else row[column] for column in columns])
    return Response(stream.getvalue(),media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="gm-smartbus-device-events.csv"','Cache-Control':'no-store'})

@router.get('/reports/gps')
def gps_report(workspace:str|None=None,device_id:uuid.UUID|None=None,from_at:datetime|None=None,to_at:datetime|None=None,
               limit:int=Query(100,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'reports.read')
    start,end=report_window(from_at,to_at)
    with fleet_scope(user,workspace) as (conn,_):
        return gps_rows(conn,start,end,device_id,limit,offset)

@router.get('/reports/gps.csv')
def gps_csv(workspace:str|None=None,device_id:uuid.UUID|None=None,from_at:datetime|None=None,to_at:datetime|None=None,
            limit:int=Query(5000,ge=1,le=5000),user=Depends(principal)):
    require(user,'reports.export')
    start,end=report_window(from_at,to_at)
    with fleet_scope(user,workspace) as (conn,_):
        rows=gps_rows(conn,start,end,device_id,limit,0)
    stream=io.StringIO(newline='')
    writer=csv.writer(stream)
    columns=('id','device_id','trip_id','device_name','platform','bus_registration','recorded_at','received_at',
             'latitude','longitude','accuracy_m','speed_mps')
    writer.writerow(columns)
    text_columns={'device_name','platform','bus_registration'}
    for row in rows:writer.writerow([csv_cell(row[column]) if column in text_columns else row[column] for column in columns])
    return Response(stream.getvalue(),media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':'attachment; filename="gm-smartbus-gps.csv"','Cache-Control':'no-store'})
