"""Real PostgreSQL/PostGIS + Redis tests. Run only against a disposable test stack."""
import os, uuid
import psycopg
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import master, scope, tenant_dsn, decrypt
from app.jobs import provision
from app.security import hasher
from app.config import settings

def login_with_otp(c,workspace,email,password):
    r=c.post('/auth/login',json={'workspace':workspace,'email':email,'password':password})
    assert r.status_code==200,r.text
    with scope(workspace) as conn:
        mail=conn.execute("SELECT id,body FROM mail_outbox WHERE recipient=%s AND purpose='login' ORDER BY created_at DESC LIMIT 1",(email.lower(),)).fetchone()
        conn.execute('DELETE FROM mail_outbox WHERE id=%s',(mail['id'],))
    code=decrypt(mail['body']).split('code is: ')[1].split('\n')[0]
    verified=c.post('/auth/verify',json={'workspace':workspace,'challenge_id':r.json()['challenge_id'],'token':code})
    assert verified.status_code==200,verified.text
    return verified

@pytest.fixture
def platform():
    c=TestClient(app)
    r=login_with_otp(c,'platform',os.environ['BOOTSTRAP_EMAIL'],os.environ['BOOTSTRAP_PASSWORD'])
    assert r.status_code==200,r.text
    c.headers.update({'Origin':settings().app_origin,'X-CSRF-Token':r.json()['csrf']})
    return c

def test_auth_csrf_and_revocation(platform):
    assert platform.get('/auth/me').json()['role']=='Super Admin'
    old=platform.headers.pop('X-CSRF-Token')
    assert platform.post('/auth/logout').status_code==403
    platform.headers['X-CSRF-Token']=old
    assert platform.post('/auth/logout').status_code==200
    assert platform.get('/auth/me').status_code==401

def test_platform_dashboard_insights(platform):
    dashboard=platform.get('/dashboard')
    assert dashboard.status_code==200,dashboard.text
    data=dashboard.json()
    assert data['insights']['active_clients']<=data['counts']['clients']
    assert data['insights']['pending_applications']>=0

def test_additional_local_origin_still_requires_valid_csrf(platform,monkeypatch):
    config=settings()
    monkeypatch.setattr(config,'app_origin','https://smartbus.example.test')
    monkeypatch.setattr(config,'additional_app_origins','http://localhost:3000')
    platform.headers['Origin']='http://localhost:3000'
    assert platform.post('/sessions/revoke-others').status_code==200
    platform.headers['Origin']='https://untrusted.example'
    assert platform.post('/sessions/revoke-others').status_code==403
    platform.headers['Origin']='http://localhost:3000'
    token=platform.headers.pop('X-CSRF-Token')
    assert platform.post('/sessions/revoke-others').status_code==403
    platform.headers['X-CSRF-Token']=token

def test_invalid_login():
    c=TestClient(app)
    assert c.post('/auth/login',json={'workspace':'platform','email':'nobody@example.com','password':'wrong'}).status_code==401
    assert c.get('/clients').status_code==401

def test_tenant_isolation_and_rbac(platform):
    suffix=uuid.uuid4().hex[:10]
    codes=['alpha-'+suffix,'beta-'+suffix]
    clients=[]
    for code in codes:
        response=platform.post('/clients',json={'code':code,'name':code,'admin_email':'owner@example.com'})
        assert response.status_code==202,response.text
        provision(response.json()['id'])
        with master() as conn: clients.append(conn.execute('SELECT * FROM clients WHERE code=%s',(code,)).fetchone())
        with scope(code) as conn:
            conn.execute("UPDATE users SET password_hash=%s WHERE email='owner@example.com'",(hasher.hash('Integration-secret-12345'),))
            assert conn.execute('SELECT postgis_version()').fetchone()
    c=TestClient(app)
    r=login_with_otp(c,codes[0],'owner@example.com','Integration-secret-12345')
    assert r.status_code==200
    c.headers.update({'Origin':settings().app_origin,'X-CSRF-Token':r.json()['csrf']})
    assert c.get('/clients').status_code==403
    assert c.get('/users').json()[0]['email']=='owner@example.com'
    role=c.post('/roles',json={'name':'Dispatcher','permissions':['dashboard.read','trips.read']})
    assert role.status_code==201
    assert c.post('/roles',json={'name':'Escalation','permissions':['clients.write']}).status_code==422
    assert c.post('/users',json={'email':'dispatcher@example.com','name':'Dispatcher','password':'Integration-secret-12345','role_id':role.json()['id']}).status_code==201
    with scope(codes[1]) as conn:
        assert conn.execute("SELECT count(*) AS n FROM users WHERE email='dispatcher@example.com'").fetchone()['n']==0
    viewer=TestClient(app)
    login_with_otp(viewer,codes[0],'dispatcher@example.com','Integration-secret-12345')
    assert viewer.get('/users').status_code==403
    assert viewer.get('/dashboard').status_code==200
    # PostgreSQL itself rejects cross-client credentials, independent of API checks.
    from psycopg.conninfo import conninfo_to_dict,make_conninfo
    opts=conninfo_to_dict(tenant_dsn(clients[0])); opts['dbname']=clients[1]['db_name']
    with pytest.raises(psycopg.OperationalError): psycopg.connect(make_conninfo(**opts))
    opts['dbname']='gm_master'
    with pytest.raises(psycopg.OperationalError): psycopg.connect(make_conninfo(**opts))
    # Revocation is immediately enforced.
    with scope(codes[0]) as conn: conn.execute("UPDATE users SET active=false WHERE email='dispatcher@example.com'")
    assert viewer.get('/dashboard').status_code==401

def test_challenge_one_time_and_reset(platform,monkeypatch):
    captured=[]
    class Queue:
        def enqueue(self,*args,**kwargs): captured.append(args)
    monkeypatch.setattr('app.main.queue',lambda _:Queue())
    c=TestClient(app)
    email=os.environ['BOOTSTRAP_EMAIL']
    r=c.post('/auth/login',json={'workspace':'platform','email':email,'password':os.environ['BOOTSTRAP_PASSWORD']})
    assert r.status_code==200
    body=latest_mail(); code=body.split('code is: ')[1].split('\n')[0]
    data={'workspace':'platform','challenge_id':r.json()['challenge_id'],'token':code}
    assert c.post('/auth/verify',json={**data,'workspace':'nonexistent'}).status_code==401
    assert c.post('/auth/verify',json=data).status_code==200
    assert c.post('/auth/verify',json=data).status_code==400
    r=c.post('/auth/challenge',json={'workspace':'platform','email':email,'purpose':'reset'})
    code=latest_mail().split('code is: ')[1].split('\n')[0]
    data={'workspace':'platform','challenge_id':r.json()['challenge_id'],'token':code,'password':'New-integration-secret-12345'}
    assert c.post('/auth/verify',json=data).status_code==200
    assert c.get('/auth/me').status_code==401
    assert platform.get('/auth/me').status_code==401
    with master() as conn:
        conn.execute('UPDATE users SET password_hash=%s WHERE email=%s',(hasher.hash(os.environ['BOOTSTRAP_PASSWORD']),email))

def test_otp_attempt_limit(monkeypatch):
    captured=[]
    class Queue:
        def enqueue(self,*args,**kwargs):captured.append(args)
    monkeypatch.setattr('app.main.queue',lambda _:Queue())
    c=TestClient(app)
    r=c.post('/auth/login',json={'workspace':'platform','email':os.environ['BOOTSTRAP_EMAIL'],'password':os.environ['BOOTSTRAP_PASSWORD']})
    assert r.status_code==200
    code=latest_mail().split('code is: ')[1].split('\n')[0]
    data={'workspace':'platform','challenge_id':r.json()['challenge_id'],'token':'invalid'}
    for _ in range(5): assert c.post('/auth/verify',json=data).status_code==400
    assert c.post('/auth/verify',json={**data,'token':code}).status_code==400

def test_mail_scope_and_encrypted_storage(platform,monkeypatch):
    from app.jobs import send_email
    from app.db import encrypt
    from psycopg.types.json import Jsonb
    sent=[]
    class SMTP:
        def __init__(self,host,port,timeout):sent.append({'host':host,'port':port})
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def starttls(self,context):sent[-1]['tls']=True
        def login(self,user,password):sent[-1]['user']=user
        def send_message(self,msg):
            sent[-1]['body']=msg.get_body(preferencelist=('plain',)).get_content()
            sent[-1]['html']=msg.get_body(preferencelist=('html',)).get_content()
    monkeypatch.setattr('app.jobs.smtplib.SMTP',SMTP)
    s=settings()
    monkeypatch.setattr(s,'platform_smtp_host','platform.smtp.example.com')
    monkeypatch.setattr(s,'platform_smtp_from','platform@example.com')
    send_email('platform','recipient@example.com','Test',encrypt('platform-body'))
    code='mail-'+uuid.uuid4().hex[:8]
    r=platform.post('/clients',json={'code':code,'name':'SMTP test','admin_email':'owner@example.com'})
    provision(r.json()['id'])
    with pytest.raises(ValueError,match='fallback is forbidden'):
        send_email(code,'recipient@example.com','Test',encrypt('tenant-body'))
    value={'host':'tenant.smtp.example.com','port':587,'username':'tenant','password':encrypt('tenant-secret'),'sender':'tenant@example.com','tls':True}
    with scope(code) as conn:
        conn.execute("INSERT INTO settings VALUES('smtp',%s)",(Jsonb(value),))
        assert conn.execute("SELECT value->>'password' AS p FROM settings WHERE key='smtp'").fetchone()['p']!='tenant-secret'
    send_email(code,'recipient@example.com','Test',encrypt('tenant-body'))
    assert [x['host'] for x in sent]==['platform.smtp.example.com','tenant.smtp.example.com']
    assert all(x['tls'] for x in sent)
    assert sent[1]['body'].strip()=='tenant-body'
    assert 'tenant-body' in sent[1]['html']

def test_background_provisioning_worker(platform):
    from redis import Redis
    from rq import Queue, SimpleWorker
    q=Queue('provision',connection=Redis.from_url(settings().redis_url))
    code='worker-'+uuid.uuid4().hex[:8]
    r=platform.post('/clients',json={'code':code,'name':'Worker validation','admin_email':'owner@example.com'})
    assert r.status_code==202
    SimpleWorker([q],connection=q.connection).work(burst=True,logging_level='WARNING')
    with master() as conn:
        row=conn.execute('SELECT status FROM clients WHERE id=%s',(r.json()['id'],)).fetchone()
        assert row['status']=='active'


def latest_mail():
    with master() as conn:
        return decrypt(conn.execute('SELECT body FROM mail_outbox ORDER BY created_at DESC LIMIT 1').fetchone()['body'])
