"""Daily route service times. Timetables describe service; GPS remains authoritative for trips."""
import uuid
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from .routes import get, route_scope
from .security import audit, principal

router = APIRouter()
IST = ZoneInfo('Asia/Kolkata')


class Service(BaseModel):
    direction: str = Field(pattern='^(up|down)$')
    departure_from: time
    departure_to: time | None = None
    arrival_by: time | None = None
    days: list[int] = Field(default_factory=lambda: list(range(7)), min_length=1, max_length=7)
    label: str = Field(default='', max_length=80)
    active: bool = True

    @field_validator('days')
    @classmethod
    def valid_days(cls, days: list[int]) -> list[int]:
        if len(set(days)) != len(days) or any(day < 0 or day > 6 for day in days):
            raise ValueError('Days must be unique numbers 0–6 (Monday–Sunday)')
        return sorted(days)

    @model_validator(mode='after')
    def valid_times(self):
        if self.departure_to and self.departure_to < self.departure_from:
            raise ValueError('Departure window cannot end before it starts')
        if self.arrival_by and self.arrival_by <= self.departure_from:
            raise ValueError('Arrival must be after departure on the same day')
        return self


class ServiceBatch(BaseModel):
    services: list[Service] = Field(min_length=1, max_length=16)


@router.get('/routes/{route_id}/services')
def list_services(route_id: uuid.UUID, workspace: str | None = None, user=Depends(principal)):
    with route_scope(user, workspace) as (conn, _):
        get(conn, 'routes', route_id)
        return conn.execute('''SELECT * FROM route_services WHERE route_id=%s
            ORDER BY departure_from,direction,id''', (route_id,)).fetchall()


@router.post('/routes/{route_id}/services', status_code=201)
def create_service(route_id: uuid.UUID, data: Service, workspace: str | None = None, user=Depends(principal)):
    with route_scope(user, workspace, True) as (conn, _):
        get(conn, 'routes', route_id)
        sid = uuid.uuid4()
        row = conn.execute('''INSERT INTO route_services
            (id,route_id,direction,departure_from,departure_to,arrival_by,days,label,active)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *''',
            (sid,route_id,data.direction,data.departure_from,data.departure_to,data.arrival_by,data.days,data.label,data.active)).fetchone()
        audit(conn,user['id'],'route.service_created',{'route_id':str(route_id),'service_id':str(sid)})
        return row


@router.post('/routes/{route_id}/services/bulk', status_code=201)
def create_services(route_id: uuid.UUID, data: ServiceBatch, workspace: str | None = None, user=Depends(principal)):
    with route_scope(user, workspace, True) as (conn, _):
        get(conn, 'routes', route_id)
        if conn.execute('SELECT 1 FROM route_services WHERE route_id=%s LIMIT 1',(route_id,)).fetchone():
            raise HTTPException(409,'This route already has service times; add or edit individual times')
        for item in data.services:
            conn.execute('''INSERT INTO route_services
                (id,route_id,direction,departure_from,departure_to,arrival_by,days,label,active)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
                (uuid.uuid4(),route_id,item.direction,item.departure_from,item.departure_to,item.arrival_by,item.days,item.label,item.active))
        audit(conn,user['id'],'route.services_created',{'route_id':str(route_id),'count':len(data.services)})
        return {'created':len(data.services)}


@router.put('/routes/{route_id}/services/{service_id}')
def update_service(route_id: uuid.UUID, service_id: uuid.UUID, data: Service, workspace: str | None = None, user=Depends(principal)):
    with route_scope(user, workspace, True) as (conn, _):
        get(conn, 'routes', route_id)
        row = conn.execute('''UPDATE route_services SET direction=%s,departure_from=%s,departure_to=%s,
            arrival_by=%s,days=%s,label=%s,active=%s,updated_at=now()
            WHERE id=%s AND route_id=%s RETURNING *''',
            (data.direction,data.departure_from,data.departure_to,data.arrival_by,data.days,data.label,data.active,service_id,route_id)).fetchone()
        if not row: raise HTTPException(404,'Service not found in this route')
        audit(conn,user['id'],'route.service_updated',{'route_id':str(route_id),'service_id':str(service_id)})
        return row


@router.delete('/routes/{route_id}/services/{service_id}')
def delete_service(route_id: uuid.UUID, service_id: uuid.UUID, workspace: str | None = None, user=Depends(principal)):
    with route_scope(user, workspace, True) as (conn, _):
        get(conn, 'routes', route_id)
        row = conn.execute('DELETE FROM route_services WHERE id=%s AND route_id=%s RETURNING id',(service_id,route_id)).fetchone()
        if not row: raise HTTPException(404,'Service not found in this route')
        audit(conn,user['id'],'route.service_deleted',{'route_id':str(route_id),'service_id':str(service_id)})
        return {'ok':True}


@router.get('/services/upcoming')
def upcoming_services(workspace: str | None = None, user=Depends(principal)):
    """Next 24 hours in the tenant's India-local timetable; no trip state mutation."""
    now = datetime.now(IST)
    with route_scope(user, workspace) as (conn, _):
        rows = conn.execute('''SELECT s.*,r.name AS route_name,b.registration AS bus_registration
            FROM route_services s JOIN routes r ON r.id=s.route_id AND r.status='active'
            LEFT JOIN buses b ON b.route_id=r.id
            WHERE s.active ORDER BY s.departure_from LIMIT 500''').fetchall()
    upcoming = []
    for day_offset in (0,1):
        date = (now + timedelta(days=day_offset)).date()
        for row in rows:
            if date.weekday() not in row['days']: continue
            departure = datetime.combine(date,row['departure_from'],IST)
            if now <= departure <= now + timedelta(hours=24):
                upcoming.append({**row,'scheduled_at':departure.isoformat()})
    return sorted(upcoming,key=lambda row:row['scheduled_at'])[:20]
