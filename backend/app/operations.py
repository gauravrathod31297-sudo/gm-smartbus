"""Record device connection transitions during active journeys."""
import logging
import time
import uuid
from fastapi import APIRouter, Depends, Query
from .db import master, scope
from .security import audit, principal, require
from .fleet import fleet_scope
from .mail import enqueue_mail
from . import email_templates

log = logging.getLogger(__name__)
router = APIRouter()


@router.get('/notifications/events')
def notification_events(workspace: str | None = None, limit: int = Query(50, ge=1, le=100),
                        offset: int = Query(0, ge=0), user=Depends(principal)):
    require(user, 'notifications.read')
    with fleet_scope(user, workspace) as (conn, _):
        return conn.execute('''SELECT e.id,e.kind,e.occurred_at,e.trip_id,d.name AS device_name,
            b.registration AS bus_registration FROM device_events e
            JOIN devices d ON d.id=e.device_id
            LEFT JOIN device_trips t ON t.id=e.trip_id
            LEFT JOIN buses b ON b.id=t.bus_id
            ORDER BY e.occurred_at DESC,e.id DESC LIMIT %s OFFSET %s''', (limit, offset)).fetchall()


def scan_workspace(code: str) -> int:
    changes = 0
    with scope(code) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(3002)')
        smtp_ready = conn.execute("SELECT 1 FROM settings WHERE key='smtp'").fetchone() is not None
        recipients = conn.execute('''SELECT u.email FROM users u
            JOIN roles r ON r.id=u.role_id
            JOIN settings p ON p.key='notifications:' || u.id::text
            WHERE u.active AND r.permissions @> ARRAY['notifications.read']::text[]
              AND p.value->>'email_notifications'='true'
              AND p.value->>'device_alerts'='true' ''').fetchall() if smtp_ready else []
        # A completed trip must not leave an alert armed for the next journey.
        conn.execute('''DELETE FROM device_alert_state s WHERE NOT EXISTS
            (SELECT 1 FROM device_trips t WHERE t.id=s.trip_id AND t.ended_at IS NULL)''')
        rows = conn.execute('''SELECT d.id AS device_id,d.name AS device_name,
            b.registration AS bus_registration,t.id AS trip_id,t.started_at,d.last_seen_at,
            s.status AS previous_status,s.trip_id AS previous_trip,
            CASE WHEN d.last_seen_at>now()-interval '90 seconds' THEN 'online' ELSE 'offline' END AS status,
            (t.started_at<now()-interval '120 seconds') AS past_grace
            FROM device_trips t JOIN devices d ON d.id=t.device_id
            JOIN buses b ON b.id=t.bus_id
            LEFT JOIN device_alert_state s ON s.device_id=d.id
            WHERE t.ended_at IS NULL AND d.active''').fetchall()
        for row in rows:
            status = row['status']
            if status == 'offline' and not row['past_grace']:
                continue
            previous = row['previous_status'] if row['previous_trip'] == row['trip_id'] else None
            if previous == status:
                continue
            conn.execute('''INSERT INTO device_alert_state(device_id,trip_id,status) VALUES(%s,%s,%s)
                ON CONFLICT(device_id) DO UPDATE SET trip_id=excluded.trip_id,status=excluded.status,changed_at=now()''',
                (row['device_id'], row['trip_id'], status))
            if status == 'online' and previous is None:
                continue
            kind = 'offline' if status == 'offline' else 'recovered'
            conn.execute('INSERT INTO device_events(id,device_id,trip_id,kind) VALUES(%s,%s,%s,%s)',
                         (uuid.uuid4(), row['device_id'], row['trip_id'], kind))
            for recipient in recipients:
                draft = email_templates.device_status(row['device_name'], row['bus_registration'], kind)
                enqueue_mail(conn, recipient['email'], draft.subject, draft.body, 'device_' + kind, 1440)
            audit(conn, None, 'device.' + kind, {'device_id': str(row['device_id']), 'trip_id': str(row['trip_id'])})
            changes += 1
    return changes


def scan_all() -> None:
    with master() as conn:
        codes = [row['code'] for row in conn.execute("SELECT code FROM clients WHERE status='active' AND licence_expires_at>now()").fetchall()]
    for code in codes:
        try:
            scan_workspace(code)
        except Exception:
            log.warning('Device health scan failed for one workspace; will retry')


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    while True:
        try:
            scan_all()
        except Exception:
            log.warning('Device health scan unavailable; will retry')
        time.sleep(30)
