"""Transactional outbox. No code/secret is written into Redis or delivery logs."""
import uuid, logging, time
from datetime import datetime, timezone, timedelta
from .db import master, scope, encrypt

log=logging.getLogger(__name__)

def enqueue_mail(conn,recipient,subject,body,purpose,minutes):
    id=uuid.uuid4()
    conn.execute('''INSERT INTO mail_outbox(id,recipient,subject,body,purpose,expires_at)
        VALUES(%s,%s,%s,%s,%s,%s)''',(id,recipient,subject,encrypt(body),purpose,datetime.now(timezone.utc)+timedelta(minutes=minutes)))
    return id

def deliver_scope(code):
    from .jobs import send_email
    with scope(code) as conn:
        conn.execute("UPDATE mail_outbox SET status='expired' WHERE status='pending' AND expires_at<=now()")
        job=conn.execute("""SELECT * FROM mail_outbox WHERE status='pending' AND next_attempt_at<=now()
            AND expires_at>now() ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1""").fetchone()
        if not job: return False
        try:
            send_email(code,job['recipient'],job['subject'],job['body'],conn,purpose=job['purpose'])
        except Exception:
            # Persist only a generic error; SMTP exceptions can contain recipients or provider secrets.
            attempts=job['attempts']+1
            conn.execute("""UPDATE mail_outbox SET attempts=%s,status=%s,last_error=%s,
                next_attempt_at=now()+(%s * interval '1 second') WHERE id=%s""",
                (attempts,'failed' if attempts>=5 else 'pending','SMTP delivery failed. Check configuration.',min(30*2**attempts,600),job['id']))
        else:
            conn.execute("UPDATE mail_outbox SET status='sent',attempts=attempts+1,sent_at=now(),last_error=NULL WHERE id=%s",(job['id'],))
    return True

def tick():
    with master() as conn:
        codes=['platform']+[r['code'] for r in conn.execute("SELECT code FROM clients WHERE status='active' AND licence_expires_at>now()").fetchall()]
    for code in codes:
        try: deliver_scope(code)
        except Exception: log.warning('Mail workspace unavailable; will retry')

if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    while True:
        try: tick()
        except Exception: log.warning('Mail outbox unavailable; will retry')
        time.sleep(2)
