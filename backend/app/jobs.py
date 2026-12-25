import uuid, secrets, smtplib
from email.message import EmailMessage
import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb
from .config import settings
from .db import master, scope, tenant_dsn, decrypt
from .schema import COMMON, ROLES
from .security import hasher, audit
from .migrations import migrate
from .mail import enqueue_mail
from . import email_templates

def provision(client_id):
    # Retry resumes the same database; the client is not routable until the transaction succeeds.
    with master() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",(client_id,))
        client=conn.execute('SELECT * FROM clients WHERE id=%s FOR UPDATE',(client_id,)).fetchone()
        if not client or client['status'] not in ('pending','failed'): return
        try:
            with psycopg.connect(settings().admin_url,autocommit=True) as admin:
                if not admin.execute('SELECT 1 FROM pg_roles WHERE rolname=%s',(client['db_user'],)).fetchone():
                    admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(client['db_user']),sql.Literal(decrypt(client['db_password']))))
                if not admin.execute('SELECT 1 FROM pg_database WHERE datname=%s',(client['db_name'],)).fetchone():
                    admin.execute(sql.SQL('CREATE DATABASE {} OWNER {}').format(sql.Identifier(client['db_name']),sql.Identifier(client['db_user'])))
                admin.execute(sql.SQL('REVOKE CONNECT ON DATABASE {} FROM PUBLIC').format(sql.Identifier(client['db_name'])))
            with psycopg.connect(settings().admin_url,autocommit=True) as admin:
                from psycopg.conninfo import conninfo_to_dict,make_conninfo
                opts=conninfo_to_dict(settings().admin_url); opts['dbname']=client['db_name']
                with psycopg.connect(make_conninfo(**opts),autocommit=True) as dbadmin:
                    dbadmin.execute('CREATE EXTENSION IF NOT EXISTS postgis')
            with psycopg.connect(tenant_dsn(client)) as tenant:
                tenant.execute(COMMON)
                migrate(tenant)
                for name,permissions in ROLES.items():
                    tenant.execute('INSERT INTO roles VALUES(%s,%s,%s,true) ON CONFLICT(name) DO NOTHING',(uuid.uuid4(),name,permissions))
                role=tenant.execute("SELECT id FROM roles WHERE name='Client Admin'").fetchone()[0]
                tenant.execute('INSERT INTO users(id,email,name,password_hash,role_id) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING',
                    (uuid.uuid4(),client['admin_email'],'Client administrator',hasher.hash(secrets.token_urlsafe(48)),role))
                audit(tenant,None,'tenant.provisioned',{'code':client['code']})
            conn.execute("UPDATE clients SET status='active' WHERE id=%s",(client_id,))
            application=conn.execute("SELECT id FROM client_applications WHERE client_id=%s",(client_id,)).fetchone()
            if application:
                draft=email_templates.workspace_ready(client['name'],client['code'],settings().app_origin)
                enqueue_mail(conn,client['admin_email'],draft.subject,draft.body,'signup_approved',10080)
            audit(conn,None,'client.provisioned',{'client_id':client_id})
        except Exception:
            conn.execute("UPDATE clients SET status='failed' WHERE id=%s",(client_id,))
            conn.commit()
            raise

def send_email(code, email, subject, body, connection=None, purpose=None):
    s=settings()
    # Authentication mail is a platform service, including first access before a
    # new client has configured its own SMTP. Operational mail remains tenant-only.
    if code=='platform' or purpose in ('login','reset'):
        if code=='platform' and connection is not None:
            row=connection.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        else:
            with master() as conn:
                row=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        if row:
            config=dict(row['value']); config['password']=decrypt(config['password'])
        else:
            config={'host':s.platform_smtp_host,'port':s.platform_smtp_port,'username':s.platform_smtp_user,
              'password':s.platform_smtp_password,'sender':s.platform_smtp_from,'tls':s.platform_smtp_tls}
    else:
        if connection is not None:
            row=connection.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        else:
            with scope(code) as conn:
                row=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        if not row: raise ValueError('Client SMTP must be configured; platform fallback is forbidden')
        config=row['value']; config['password']=decrypt(config['password'])
    if not config['host']: raise ValueError('SMTP is not configured')
    plain=decrypt(body)
    msg=EmailMessage(); msg['From']=config['sender']; msg['To']=email; msg['Subject']=subject
    msg.set_content(plain)
    msg.add_alternative(email_templates.html_message(plain),subtype='html')
    with smtplib.SMTP(config['host'],config['port'],timeout=15) as server:
        if config['tls']:
            import ssl
            server.starttls(context=ssl.create_default_context())
        if config['username']: server.login(config['username'],config['password'])
        server.send_message(msg)
