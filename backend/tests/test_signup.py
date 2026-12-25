import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.db import master,scope,decrypt
from app.jobs import provision
from app.mail import deliver_scope
from app.config import settings
from test_integration import platform

def application():
    code='signup-'+uuid.uuid4().hex[:9]
    return {'code':code,'company_name':'New Transit','contact_name':'Test Applicant',
            'contact_email':'applicant@example.com','contact_phone':'+919876543210',
            'notes':'Interested in bus tracking'}

def test_signup_approval_provisioning_and_mail(platform,monkeypatch):
    class Queue:
        def enqueue(self,*args,**kwargs): pass
    monkeypatch.setattr('app.main.queue',lambda _:Queue())
    data=application(); visitor=TestClient(app)
    r=visitor.post('/signup',json=data)
    assert r.status_code==202,r.text
    with master() as conn:
        assert not conn.execute('SELECT 1 FROM clients WHERE code=%s',(data['code'],)).fetchone()
        mail=conn.execute("SELECT recipient,body FROM mail_outbox WHERE purpose='signup_admin' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert 'Interested in bus tracking' in decrypt(mail['body'])
        receipt=conn.execute("SELECT recipient,body FROM mail_outbox WHERE purpose='signup_received' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert receipt['recipient']==data['contact_email']
        assert 'only after approval' in decrypt(receipt['body'])
    assert visitor.get('/applications').status_code==401
    assert platform.get('/applications').status_code==200
    approved=platform.post('/applications/'+r.json()['id']+'/approve')
    assert approved.status_code==202,approved.text
    assert platform.post('/applications/'+r.json()['id']+'/approve').status_code==409
    with master() as conn: assert conn.execute('SELECT status FROM clients WHERE code=%s',(data['code'],)).fetchone()['status']=='pending'
    provision(approved.json()['id'])
    with master() as conn:
        assert conn.execute('SELECT status FROM clients WHERE code=%s',(data['code'],)).fetchone()['status']=='active'
        welcome=conn.execute("SELECT recipient,body FROM mail_outbox WHERE purpose='signup_approved' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert welcome['recipient']==data['contact_email']
        assert data['code'] in decrypt(welcome['body'])
    with scope(data['code']) as conn:
        assert conn.execute('SELECT email FROM users').fetchone()['email']==data['contact_email']
    reset=visitor.post('/auth/challenge',json={'workspace':data['code'],'email':data['contact_email'],'purpose':'reset'})
    assert reset.status_code==200
    with scope(data['code']) as conn:
        reset_mail=conn.execute("SELECT body FROM mail_outbox WHERE purpose='reset' ORDER BY created_at DESC LIMIT 1").fetchone()
        import re
        assert reset_mail and re.search(r'reset code is: [0-9]{8}(?![0-9])',decrypt(reset_mail['body']))
    sent=[]
    monkeypatch.setattr('app.jobs.send_email',lambda *args,**kwargs:sent.append(kwargs.get('purpose')))
    assert deliver_scope(data['code'])
    assert 'reset' in sent

def test_rejected_signup_creates_no_database(platform):
    data=application(); c=TestClient(app)
    r=c.post('/signup',json=data)
    assert r.status_code==202
    assert platform.post('/applications/'+r.json()['id']+'/reject').status_code==200
    assert platform.post('/applications/'+r.json()['id']+'/approve').status_code==409
    with master() as conn:
        assert not conn.execute('SELECT 1 FROM clients WHERE code=%s',(data['code'],)).fetchone()
        declined=conn.execute("SELECT recipient,body FROM mail_outbox WHERE purpose='signup_rejected' ORDER BY created_at DESC LIMIT 1").fetchone()
        assert declined['recipient']==data['contact_email']
        assert 'No company workspace or client database was created' in decrypt(declined['body'])

def test_signup_generates_workspace_code(platform):
    data=application(); data.pop('code')
    r=TestClient(app).post('/signup',json=data)
    assert r.status_code==202,r.text
    row=next(x for x in platform.get('/applications').json() if x['id']==r.json()['id'])
    assert row['code'].startswith('new-transit-')
    assert len(row['code'])<=39

def test_password_step_does_not_create_session(platform):
    with master() as conn:
        user=conn.execute('SELECT email FROM users LIMIT 1').fetchone()
    # Existing platform fixture confirms a completed OTP; a fresh login challenge
    # must not itself produce an authenticated browser cookie.
    from os import environ
    c=TestClient(app)
    r=c.post('/auth/login',json={'workspace':'platform','email':environ['BOOTSTRAP_EMAIL'],'password':environ['BOOTSTRAP_PASSWORD']})
    assert r.status_code==200 and 'challenge_id' in r.json()
    assert c.get('/auth/me').status_code==401
