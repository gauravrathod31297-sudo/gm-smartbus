"""Create an operational bus and its route in one tenant transaction."""
import uuid
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, field_validator

from .administration import locked_actor
from .db import master
from .fleet import Bus, Device, Driver, fleet_scope, generate_device_serial, issue_pairing_otp
from .routes import Route, Stop, refresh_geometry
from .security import audit, challenge_digest, principal, require

router = APIRouter()


class CompleteSetup(BaseModel):
    bus: Bus
    driver: Driver
    device: Device
    route: Route
    stops: list[Stop] = Field(min_length=2, max_length=100)

    @field_validator('stops')
    @classmethod
    def distinct_stops(cls, stops):
        keys = [(s.name.casefold(), round(s.latitude, 6), round(s.longitude, 6)) for s in stops]
        if len(set(keys)) != len(keys):
            raise ValueError('Each route stop must be unique')
        if any(not s.active for s in stops):
            raise ValueError('New route stops must be active')
        return stops


@router.post('/quick-setup', status_code=201)
def create_complete_setup(data: CompleteSetup, response: Response, workspace: str | None = None, user=Depends(principal)):
    require(user, 'routes.write')
    if user['code'] == 'platform':
        with master() as control:
            require(locked_actor(control, user, 'routes.write'), 'routes.write')
    with fleet_scope(user, workspace, True) as (conn, code):
        if user['code'] != 'platform':
            locked_actor(conn, user, 'routes.write')
        conn.execute('SELECT pg_advisory_xact_lock(4001)')
        if data.driver.licence_expires_on < date.today():
            raise HTTPException(422, 'Driver licence must not be expired')
        if data.bus.status != 'active' or not data.driver.active or not data.device.active or data.route.status != 'active':
            raise HTTPException(422, 'Bus, driver, device and route must be active for complete setup')
        bus_id, driver_id, device_id, route_id, version_id = (uuid.uuid4() for _ in range(5))
        conn.execute('INSERT INTO buses(id,name,registration,capacity,status) VALUES(%s,%s,%s,%s,%s)',
                     (bus_id, data.bus.name, data.bus.registration, data.bus.capacity, data.bus.status))
        conn.execute('INSERT INTO drivers(id,name,phone,licence_number,licence_expires_on,active) VALUES(%s,%s,%s,%s,%s,%s)',
                     (driver_id, data.driver.name, data.driver.phone, data.driver.licence_number, data.driver.licence_expires_on, True))
        device_serial = data.device.serial_number or generate_device_serial(conn)
        conn.execute('INSERT INTO devices(id,name,serial_number,active,platform) VALUES(%s,%s,%s,true,%s)',
                     (device_id, data.device.name, device_serial, data.device.platform))
        conn.execute('INSERT INTO bus_assignments(id,bus_id,driver_id,device_id,assigned_by) VALUES(%s,%s,%s,%s,%s)',
                     (uuid.uuid4(), bus_id, driver_id, device_id, user['id']))
        conn.execute('INSERT INTO routes(id,name,code,status) VALUES(%s,%s,%s,%s)',
                     (route_id, data.route.name, data.route.code, data.route.status))
        conn.execute('UPDATE buses SET route_id=%s WHERE id=%s',(route_id,bus_id))
        conn.execute('INSERT INTO route_versions(id,route_id,version,created_by) VALUES(%s,%s,1,%s)',
                     (version_id, route_id, user['id']))
        stop_ids = []
        for stop in data.stops:
            stop_id = uuid.uuid4()
            stop_ids.append(stop_id)
            conn.execute('''INSERT INTO stops(id,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,active)
              VALUES(%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,true)''',
              (stop_id, stop.name, stop.name_hi, stop.name_mr, stop.name_gu, stop.latitude, stop.longitude,
               stop.longitude, stop.latitude, stop.address, stop.landmark))
        # Leave DOWN empty: the route API derives it from UP on every read, so
        # edits to the outward stop order also update the return journey.
        for sequence, stop_id in enumerate(stop_ids, 1):
            conn.execute('''INSERT INTO route_stops(id,route_version_id,stop_id,direction,sequence,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,stop_active)
              SELECT %s,%s,id,'up',%s,name,name_hi,name_mr,name_gu,latitude,longitude,location,address,landmark,active FROM stops WHERE id=%s''',
              (uuid.uuid4(), version_id, sequence, stop_id))
        refresh_geometry(conn, version_id)
        secret = issue_pairing_otp(code, device_id) if data.device.platform == 'android' else secrets.token_hex(6).upper()
        expires = datetime.now(timezone.utc) + timedelta(minutes=10)
        conn.execute('UPDATE devices SET activation_hash=%s,activation_expires_at=%s WHERE id=%s',
                     (challenge_digest(device_id, secret), expires, device_id))
        audit(conn, user['id'], 'fleet.complete_setup_created',
              {'bus_id': str(bus_id), 'driver_id': str(driver_id), 'device_id': str(device_id),
               'route_id': str(route_id), 'stops': len(stop_ids)})
    response.headers['Cache-Control'] = 'no-store'
    return {'workspace': code, 'bus_id': bus_id, 'driver_id': driver_id, 'device_id': device_id,
            'device_serial_number': device_serial,
            'route_id': route_id, 'stop_ids': stop_ids, 'activation_code': secret, 'expires_at': expires}
