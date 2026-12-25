import uuid,re
from datetime import datetime,timezone,timedelta
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import master,scope,decrypt
from app.security import hasher
from app.jobs import provision
from app.config import settings
from test_integration import platform,login_with_otp

@pytest.fixture
def tenant(platform):
    code='admin-'+uuid.uuid4().hex[:10]
    r=platform.post('/clients',json={'code':code,'name':'Administration test','admin_email':'owner@example.com'})
    assert r.status_code==202,r.text
    provision(r.json()['id'])
    with scope(code) as conn:
        conn.execute("UPDATE users SET password_hash=%s",(hasher.hash('Testing-password-12345'),))
    c=sign_in(code,'owner@example.com')
    return c,code,r.json()['id']

def sign_in(code,email):
    c=TestClient(app)
    r=login_with_otp(c,code,email,'Testing-password-12345')
    assert r.status_code==200,r.text
    c.headers.update({'Origin':settings().app_origin,'X-CSRF-Token':r.json()['csrf']})
    return c

def test_last_admin_and_deactivation(tenant):
    c,code,_=tenant
    owner=c.get('/users').json()[0]
    roles={r['name']:r for r in c.get('/roles').json()}
    body={'name':'Owner updated','role_id':owner['role_id'],'active':False}
    assert c.patch('/users/'+owner['id'],json=body).status_code==409
    assert c.patch('/users/'+owner['id'],json={**body,'active':True,'role_id':roles['Viewer']['id']}).status_code==409
    assert c.patch('/users/'+owner['id'],json={**body,'active':True}).status_code==200
    r=c.post('/users',json={'name':'Second admin','email':'second@example.com','role_id':owner['role_id'],'password':'Testing-password-12345'})
    assert r.status_code==201
    second=sign_in(code,'second@example.com')
    assert c.patch('/users/'+r.json()['id'],json=body).status_code==200
    assert second.get('/auth/me').status_code==401
    assert c.patch('/users/'+owner['id'],json=body).status_code==409

def test_user_delete_reset_and_announcement_settings(tenant):
    c,code,_=tenant
    owner=c.get('/users').json()[0]
    assert c.delete('/users/'+owner['id']).status_code==409
    role=next(r for r in c.get('/roles').json() if r['name']=='Viewer')
    email='member-'+uuid.uuid4().hex[:10]+'@example.com'
    created=c.post('/users',json={'name':'Trip viewer','email':email,'role_id':role['id'],'password':'Testing-password-12345'})
    assert created.status_code==201
    user_id=created.json()['id']
    auto=TestClient(app).post('/auth/login',json={'email':email,'password':'Testing-password-12345'})
    assert auto.status_code==200 and auto.json()['workspace']==code
    assert c.post('/users/'+user_id+'/reset').status_code==202
    with scope(code) as conn:
        mail=conn.execute("SELECT body FROM mail_outbox WHERE recipient=%s AND purpose='reset'",(email,)).fetchone()
        assert mail and re.search(r'Your reset code is: [0-9]{8}(?![0-9])',decrypt(mail['body']))
    assert c.put('/settings/announcements',json={'languages':['mr','hi']}).status_code==200
    assert c.get('/settings/announcements').json()=={'languages':['mr','hi']}
    assert c.put('/settings/announcements',json={'languages':['mr','mr']}).status_code==422
    assert c.delete('/users/'+user_id).status_code==200
    assert all(u['id']!=user_id for u in c.get('/users').json())
    assert any(x['page']=='Users' for x in c.get('/search?q=owner').json())
    assert c.get('/search?q=x').status_code==422

def test_platform_can_reset_selected_client_administrator(tenant,platform):
    client,code,client_id=tenant
    admins=platform.get(f'/clients/{client_id}/admins')
    assert admins.status_code==200 and len(admins.json())==1
    admin=admins.json()[0]
    assert admin['email']=='owner@example.com'
    assert client.get(f'/clients/{client_id}/admins').status_code==403
    assert platform.post(f'/clients/{client_id}/admins/{uuid.uuid4()}/reset').status_code==404
    reset=platform.post(f"/clients/{client_id}/admins/{admin['id']}/reset")
    assert reset.status_code==202,reset.text
    with scope(code) as conn:
        queued=conn.execute("SELECT recipient,purpose,status,body FROM mail_outbox WHERE recipient=%s AND purpose='reset' ORDER BY created_at DESC LIMIT 1",(admin['email'],)).fetchone()
        assert queued['recipient']==admin['email'] and queued['purpose']=='reset' and queued['status']=='pending'
        assert re.search(r'Your reset code is: [0-9]{8}(?![0-9])',decrypt(queued['body']))
        challenge=conn.execute("SELECT purpose,used FROM challenges WHERE user_id=%s ORDER BY expires_at DESC LIMIT 1",(admin['id'],)).fetchone()
        assert challenge=={'purpose':'reset','used':False}

def test_role_lifecycle_and_privilege_boundary(tenant):
    c,code,_=tenant
    builtin=c.get('/roles').json()[0]
    assert c.patch('/roles/'+builtin['id'],json={'name':'Changed','permissions':[]}).status_code==409
    role=c.post('/roles',json={'name':'Delegated','permissions':['users.read','users.write','roles.read','roles.write','dashboard.read']}).json()
    u=c.post('/users',json={'name':'Delegate','email':'delegate@example.com','role_id':role['id'],'password':'Testing-password-12345'})
    assert u.status_code==201
    delegate=sign_in(code,'delegate@example.com')
    owner=next(u for u in c.get('/users').json() if u['email']=='owner@example.com')
    assert delegate.patch('/users/'+owner['id'],json={'name':'Hijacked','role_id':role['id'],'active':False}).status_code==403
    assert delegate.patch('/roles/'+role['id'],json={'name':'Escalated','permissions':['settings.write']}).status_code==403
    assert c.delete('/roles/'+role['id']).status_code==409
    assert c.patch('/roles/'+role['id'],json={'name':'Read only','permissions':['dashboard.read']}).status_code==200
    assert delegate.get('/auth/me').status_code==401
    unused=c.post('/roles',json={'name':'Unused','permissions':[]}).json()
    assert c.delete('/roles/'+unused['id']).status_code==200

def test_suspend_expiry_and_seat_limit(tenant,platform):
    c,code,id=tenant
    updated=platform.patch('/clients/'+id,json={'name':'Renamed company','admin_email':'contact@example.com'})
    assert updated.status_code==200,updated.text
    row=next(row for row in platform.get('/clients').json() if row['id']==id)
    assert row['name']=='Renamed company' and row['admin_email']=='contact@example.com'
    assert c.patch('/clients/'+id,json={'name':'Denied','admin_email':'wrong@example.com'}).status_code==403
    assert c.get('/auth/me').status_code==200 # Contact metadata does not change the login email.
    assert platform.patch('/clients/'+id+'/status',json={'status':'suspended'}).status_code==200
    assert c.get('/auth/me').status_code==401
    provision(id) # A stale provisioning job must never reactivate a suspended client.
    with master() as conn: assert conn.execute('SELECT status FROM clients WHERE id=%s',(id,)).fetchone()['status']=='suspended'
    assert platform.patch('/clients/'+id+'/status',json={'status':'active'}).status_code==200
    assert c.get('/auth/me').status_code==401
    c=sign_in(code,'owner@example.com')
    licence={'plan':'Small','max_users':1,'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}
    assert platform.put('/clients/'+id+'/licence',json=licence).status_code==200
    client_licence=c.get('/licence').json()
    assert client_licence['max_users']==1
    assert client_licence['active_users']>=1
    assert client_licence['available_seats']==0
    assert any(str(row['id'])==id for row in platform.get('/licence/clients').json())
    assert c.get('/licence/clients').status_code==403
    role=c.get('/roles').json()[0]['id']
    assert c.post('/users',json={'name':'Over quota','email':'quota@example.com','role_id':role,'password':'Testing-password-12345'}).status_code==409
    licence['expires_at']=(datetime.now(timezone.utc)-timedelta(seconds=1)).isoformat()
    assert platform.put('/clients/'+id+'/licence',json=licence).status_code==200
    assert c.get('/dashboard').status_code==401
    assert TestClient(app).post('/auth/login',json={'workspace':code,'email':'owner@example.com','password':'Testing-password-12345'}).status_code==401

def test_branding_preferences_and_pagination(tenant,platform):
    c,code,_=tenant
    b={'display_name':'Sunrise Transit','accent_color':'#065f46','support_email':'support@example.com'}
    assert c.put('/settings/branding',json=b).status_code==200
    assert c.get('/settings/branding').json()==b
    assert platform.get('/settings/branding').json()['display_name']=='GM SmartBus'
    assert c.put('/settings/branding',json={**b,'accent_color':'url(evil)'}).status_code==422
    prefs={'email_notifications':False,'trip_alerts':False,'device_alerts':True}
    assert c.put('/notifications/preferences',json=prefs).status_code==200
    assert c.get('/notifications/preferences').json()==prefs
    assert c.get('/users?limit=0').status_code==422
    assert c.get('/users?limit=1&offset=1').json()==[]
    assert len(c.get('/audit?limit=1').json())==1

def test_invitations_and_transactional_outbox(tenant,monkeypatch):
    c,code,_=tenant
    from app.mail import deliver_scope,enqueue_mail
    role=c.get('/roles').json()[0]['id']
    r=c.post('/invitations',json={'name':'Invited person','email':'invited@example.com','role_id':role})
    assert r.status_code==201
    with scope(code) as conn:
        mail=conn.execute('SELECT * FROM mail_outbox').fetchone()
        assert mail['status']=='pending'
        assert 'Forgot password' in decrypt(mail['body'])
        assert 'Forgot password' not in mail['body']
    sent=[]
    monkeypatch.setattr('app.jobs.send_email',lambda *args,**kwargs:sent.append(args))
    assert deliver_scope(code)
    assert not deliver_scope(code)
    assert len(sent)==1
    assert c.get('/mail').status_code==403
    with scope(code) as conn:
        assert conn.execute("SELECT status FROM mail_outbox WHERE recipient='invited@example.com'").fetchone()['status']=='sent'
    # A rolled-back user/mail transaction leaves neither a message nor a partial account.
    with pytest.raises(RuntimeError):
        with scope(code) as conn:
            enqueue_mail(conn,'rollback@example.com','Test','No message','test',10)
            raise RuntimeError('rollback')
    with scope(code) as conn: assert conn.execute("SELECT count(*) AS n FROM mail_outbox WHERE recipient='rollback@example.com'").fetchone()['n']==0

def test_delivery_failure_and_expiry(tenant,monkeypatch):
    c,code,_=tenant
    from app.mail import deliver_scope,enqueue_mail
    def fail(*args,**kwargs): raise RuntimeError('provider secret must not be logged')
    monkeypatch.setattr('app.jobs.send_email',fail)
    with scope(code) as conn: id=enqueue_mail(conn,'test@example.com','Test','test','test',10)
    for _ in range(5):
        with scope(code) as conn: conn.execute('UPDATE mail_outbox SET next_attempt_at=now() WHERE id=%s',(id,))
        deliver_scope(code)
    assert c.get('/mail').status_code==403
    with scope(code) as conn:
        row=conn.execute('SELECT status,attempts,last_error FROM mail_outbox WHERE id=%s',(id,)).fetchone()
    assert row['status']=='failed' and row['attempts']==5
    assert 'provider secret' not in row['last_error']
    with scope(code) as conn: expired=enqueue_mail(conn,'test@example.com','Expired','no','test',-1)
    deliver_scope(code)
    with scope(code) as conn: assert conn.execute('SELECT status FROM mail_outbox WHERE id=%s',(expired,)).fetchone()['status']=='expired'

def test_migrations_repeat_safely(tenant):
    from app.migrations import migrate
    _,code,_=tenant
    with scope(code) as conn:
        migrate(conn); migrate(conn)
        assert conn.execute('SELECT count(*) AS n FROM users').fetchone()['n']==1
        assert conn.execute('SELECT count(*) AS n FROM schema_version WHERE version=2').fetchone()['n']==1

def test_concurrent_last_admin_protection(tenant):
    from concurrent.futures import ThreadPoolExecutor
    c,code,_=tenant
    owner=c.get('/users').json()[0]
    r=c.post('/users',json={'name':'Second admin','email':'race@example.com','role_id':owner['role_id'],'password':'Testing-password-12345'})
    other=sign_in(code,'race@example.com')
    def remove(client,id):
        return client.patch('/users/'+id,json={'name':'Race admin','role_id':owner['role_id'],'active':False}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures=[executor.submit(remove,c,owner['id']),executor.submit(remove,other,r.json()['id'])]
        results=[f.result(timeout=15) for f in futures]
    assert sorted(results)==[200,409]
    with scope(code) as conn: assert conn.execute('SELECT count(*) AS n FROM users WHERE active').fetchone()['n']==1

def test_concurrent_seat_reservation(tenant,platform):
    from concurrent.futures import ThreadPoolExecutor
    c,code,id=tenant
    assert platform.put('/clients/'+id+'/licence',json={'plan':'Two seats','max_users':2,'expires_at':(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()}).status_code==200
    role=c.get('/roles').json()[0]['id']
    other=sign_in(code,'owner@example.com')
    def reserve(client,email):
        return client.post('/invitations',json={'name':'Reserved seat','email':email,'role_id':role}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures=[executor.submit(reserve,c,'one@example.com'),executor.submit(reserve,other,'two@example.com')]
        results=[f.result(timeout=15) for f in futures]
    assert sorted(results)==[201,409]
    with scope(code) as conn: assert conn.execute('SELECT count(*) AS n FROM users WHERE active').fetchone()['n']==2

def test_smtp_redaction_and_keep_password(tenant):
    c,code,_=tenant
    smtp={'host':'smtp.example.com','port':587,'username':'sender','password':'my-smtp-secret','sender':'sender@example.com','tls':True}
    assert c.put('/settings/smtp',json=smtp).status_code==200
    result=c.get('/settings/smtp').json()
    assert 'password' not in result and result['configured']
    assert c.put('/settings/smtp',json={**smtp,'password':'','username':'updated'}).status_code==200
    with scope(code) as conn: assert decrypt(conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()['value']['password'])=='my-smtp-secret'
    test=c.post('/settings/smtp/test',json={})
    assert test.status_code==202
    with scope(code) as conn: assert conn.execute('SELECT recipient FROM mail_outbox WHERE id=%s',(test.json()['id'],)).fetchone()['recipient']=='owner@example.com'

def test_platform_smtp_can_be_managed_without_secret_disclosure(platform):
    smtp={'host':'platform.smtp.example.com','port':587,'username':'platform-user','password':'platform-secret','sender':'platform@example.com','tls':True}
    assert platform.put('/settings/smtp',json={**smtp,'host':'GM BUS'}).status_code==422
    assert platform.put('/settings/smtp',json=smtp).status_code==200
    result=platform.get('/settings/smtp').json()
    assert result['configured'] and result['source']=='dashboard' and 'password' not in result
    assert platform.put('/settings/smtp',json={**smtp,'password':'','username':'changed'}).status_code==200
    with master() as conn:
        saved=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()['value']
        assert saved['password']!='platform-secret' and decrypt(saved['password'])=='platform-secret'
        conn.execute("DELETE FROM settings WHERE key='smtp'")

def test_platform_custom_role_and_assignable_catalog(platform):
    role=platform.post('/roles',json={'name':'Platform observer '+uuid.uuid4().hex[:6],'permissions':['clients.read','dashboard.read']})
    assert role.status_code==201,role.text
    assert platform.patch('/roles/'+role.json()['id'],json={'name':'Platform observer updated '+uuid.uuid4().hex[:6],'permissions':['clients.read']}).status_code==200
    assert platform.delete('/roles/'+role.json()['id']).status_code==200
    assert platform.get('/roles/assignable').status_code==200

def test_workspace_code_normalization(platform):
    code='upper-'+uuid.uuid4().hex[:8]
    r=platform.post('/clients',json={'code':'  '+code.upper()+'  ','name':'Code normalization','admin_email':'owner@example.com'})
    assert r.status_code==202,r.text
    with master() as conn:
        assert conn.execute('SELECT code FROM clients WHERE id=%s',(r.json()['id'],)).fetchone()['code']==code
    assert platform.post('/clients',json={'code':' PLATFORM ','name':'Reserved code','admin_email':'owner@example.com'}).status_code==422
