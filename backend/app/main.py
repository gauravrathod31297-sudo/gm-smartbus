import uuid, secrets, re, unicodedata
import psycopg
from psycopg.rows import dict_row
from datetime import datetime, timezone, timedelta
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, Request, Response, Query
from pydantic import BaseModel, EmailStr, Field, field_validator
from psycopg.types.json import Jsonb
from psycopg.errors import UniqueViolation
from redis import Redis
from rq import Queue
from .config import settings
from .db import master, scope, encrypt, tenant_dsn
from .security import principal, require, audit, hasher, DUMMY, digest, rate_limit, new_session, challenge_digest, reset_otp
from .schema import PERMISSIONS, allowed_permissions

from .administration import router, locked_actor, permitted_role, check_seats
from .mail import enqueue_mail
from . import email_templates
from .fleet import router as fleet_router
from .routes import router as routes_router
from .tracking import router as tracking_router
from .reports import router as reports_router
from .trips import router as trips_router
from .deployment import router as deployment_router
from .operations import router as operations_router
from .quick_setup import router as quick_setup_router
from .navigation import router as navigation_router
from .schedules import router as schedules_router

app=FastAPI(title='GM SmartBus Enterprise',version='0.4.0')
app.include_router(router)
app.include_router(fleet_router)
app.include_router(routes_router)
app.include_router(tracking_router)
app.include_router(reports_router)
app.include_router(trips_router)
app.include_router(deployment_router)
app.include_router(operations_router)
app.include_router(quick_setup_router)
app.include_router(navigation_router)
app.include_router(schedules_router)
def queue(name): return Queue(name,connection=Redis.from_url(settings().redis_url))

class Login(BaseModel):
    workspace: str | None = Field(default=None,pattern=r'^(platform|[a-z][a-z0-9-]{2,39})$')
    email: EmailStr
    password: str = Field(default='',max_length=256)
class Challenge(Login):
    purpose: Literal['reset']='reset'
class Verify(BaseModel):
    workspace: str
    challenge_id: uuid.UUID
    token: str = Field(min_length=1,max_length=128)
    password: str = Field(default='',max_length=256)

def login_workspace(email: str, supplied: str | None) -> str:
    if supplied: return supplied
    email=email.lower()
    matches=[]
    with master() as conn:
        if conn.execute('SELECT 1 FROM users WHERE email=%s AND active',(email,)).fetchone():
            matches.append('platform')
        clients=conn.execute("SELECT * FROM clients WHERE status='active' AND licence_expires_at>now()").fetchall()
    for client in clients:
        with psycopg.connect(tenant_dsn(client),row_factory=dict_row,connect_timeout=3) as tenant:
            if tenant.execute('SELECT 1 FROM users WHERE email=%s AND active',(email,)).fetchone():
                matches.append(client['code'])
    if len(matches)>1:
        raise HTTPException(409,'This email belongs to multiple companies. Contact your administrator for a unique sign-in email.')
    return matches[0] if matches else 'platform'
class Client(BaseModel):
    code: str = Field(pattern=r'^[a-z][a-z0-9-]{2,39}$')
    name: str = Field(min_length=2,max_length=150)
    admin_email: EmailStr

    @field_validator('code', mode='before')
    @classmethod
    def normalize_code(cls, value):
        return value.strip().lower() if isinstance(value,str) else value

class Application(BaseModel):
    code: str | None = Field(default=None,pattern=r'^[a-z][a-z0-9-]{2,39}$')
    company_name: str = Field(min_length=2,max_length=150)
    contact_name: str = Field(min_length=2,max_length=100)
    contact_email: EmailStr
    contact_phone: str = Field(min_length=7,max_length=30,pattern=r'^[+0-9() .-]+$')
    notes: str = Field(default='',max_length=1000)
    @field_validator('code',mode='before')
    @classmethod
    def normalize_code(cls,value):
        return value.strip().lower() if isinstance(value,str) else value

class Role(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    permissions: list[str]
class User(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2,max_length=100)
    password: str = Field(min_length=14,max_length=256)
    role_id: uuid.UUID
class SMTP(BaseModel):
    host: str = Field(min_length=1,max_length=255)
    port: int = Field(ge=1,le=65535,default=587)
    username: str = ''
    password: str = Field(default='',max_length=1024)
    sender: EmailStr
    tls: bool = True
    @field_validator('host')
    @classmethod
    def valid_host(cls,value):
        if value!=value.strip() or any(char.isspace() for char in value):
            raise ValueError('SMTP hostname cannot contain spaces')
        return value

@app.exception_handler(UniqueViolation)
async def conflict(request,exc):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=409,content={'detail':'This record already exists'})

@app.get('/health')
def health():
    with master() as conn: conn.execute('SELECT 1')
    Redis.from_url(settings().redis_url).ping()
    return {'status':'ok'}

@app.post('/auth/login')
def login(data:Login,request:Request,response:Response):
    rate_limit('login-ip:'+request.client.host,50)
    rate_limit('login-email:'+data.email.lower())
    code=login_workspace(str(data.email),data.workspace)
    with scope(code) as conn:
        user=conn.execute('SELECT * FROM users WHERE email=%s',(data.email.lower(),)).fetchone()
        valid=hasher.verify(data.password,user['password_hash'] if user else DUMMY)
        if not user or not valid or not user['active']:
            audit(conn,None,'auth.login_failed'); conn.commit()
            raise HTTPException(401,'Invalid credentials or unavailable workspace')
        challenge_id=uuid.uuid4(); token=f'{secrets.randbelow(1000000):06}'
        conn.execute("UPDATE challenges SET used=true WHERE user_id=%s AND purpose='login'",(user['id'],))
        conn.execute('INSERT INTO challenges(id,user_id,purpose,token_hash,expires_at) VALUES(%s,%s,%s,%s,%s)',
            (challenge_id,user['id'],'login',challenge_digest(challenge_id,token),datetime.now(timezone.utc)+timedelta(minutes=10)))
        draft=email_templates.login_code(token)
        enqueue_mail(conn,user['email'],draft.subject,draft.body,'login',10)
        audit(conn,user['id'],'auth.login_otp_requested')
        return {'challenge_id':str(challenge_id),'workspace':code,'message':'If eligible, a login code will be emailed.'}

@app.post('/auth/challenge')
def challenge(data:Challenge,request:Request):
    rate_limit('challenge-ip:'+request.client.host,30)
    rate_limit('challenge-email:'+data.email.lower(),3)
    challenge_id=uuid.uuid4()
    code=login_workspace(str(data.email),data.workspace)
    try:
        with scope(code) as conn:
            user=conn.execute('SELECT * FROM users WHERE email=%s AND active',(data.email.lower(),)).fetchone()
            if user:
                token=reset_otp()
                conn.execute('UPDATE challenges SET used=true WHERE user_id=%s AND purpose=%s',(user['id'],data.purpose))
                conn.execute('INSERT INTO challenges(id,user_id,purpose,token_hash,expires_at) VALUES(%s,%s,%s,%s,%s)',
                    (challenge_id,user['id'],data.purpose,challenge_digest(challenge_id,token),datetime.now(timezone.utc)+timedelta(minutes=10)))
                audit(conn,user['id'],'auth.'+data.purpose+'_requested')
                draft=email_templates.verification_code(token,data.purpose)
                enqueue_mail(conn,str(data.email),draft.subject,draft.body,data.purpose,10)
    except HTTPException as exc:
        if exc.status_code!=401: raise
    return {'challenge_id':str(challenge_id),'workspace':code,'message':'If the account is eligible, a code will be emailed.'}

@app.post('/auth/verify')
def verify(data:Verify,request:Request,response:Response):
    rate_limit('verify-ip:'+request.client.host,30)
    with scope(data.workspace) as conn:
        row=conn.execute('SELECT * FROM challenges WHERE id=%s FOR UPDATE',(data.challenge_id,)).fetchone()
        if not row or row['used'] or row['expires_at']<=datetime.now(timezone.utc) or row['attempts']>=5:
            raise HTTPException(400,'Invalid or expired code')
        conn.execute('UPDATE challenges SET attempts=attempts+1 WHERE id=%s',(data.challenge_id,))
        if not secrets.compare_digest(row['token_hash'],challenge_digest(data.challenge_id,data.token)):
            conn.commit(); raise HTTPException(400,'Invalid or expired code')
        user=conn.execute('SELECT * FROM users WHERE id=%s AND active',(row['user_id'],)).fetchone()
        if not user: raise HTTPException(400,'Invalid or expired code')
        if row['purpose']=='reset':
            if len(data.password)<14: conn.commit(); raise HTTPException(422,'Use at least 14 characters')
            conn.execute('UPDATE users SET password_hash=%s WHERE id=%s',(hasher.hash(data.password),user['id']))
            conn.execute('DELETE FROM sessions WHERE user_id=%s',(user['id'],))
            conn.execute('UPDATE challenges SET used=true WHERE user_id=%s',(user['id'],))
            audit(conn,user['id'],'auth.password_reset')
            return {'ok':True,'message':'Password reset. Sign in with your password and email code.'}
        elif row['purpose']!='login':
            raise HTTPException(400,'Invalid or expired code')
        conn.execute('UPDATE challenges SET used=true WHERE id=%s',(data.challenge_id,))
        return new_session(conn,user,response,data.workspace)

@app.post('/signup',status_code=202)
def signup(data:Application,request:Request):
    rate_limit('signup-ip:'+request.client.host,10,3600)
    rate_limit('signup-email:'+data.contact_email.lower(),3,3600)
    if data.code=='platform': raise HTTPException(422,'Reserved workspace code')
    id=uuid.uuid4()
    with master() as conn:
        slug=re.sub(r'[^a-z0-9]+','-',unicodedata.normalize('NFKD',data.company_name).lower()).strip('-')[:26].strip('-')
        if not slug or not slug[0].isalpha(): slug='company'
        code=data.code or f'{slug}-{id.hex[:8]}'
        if conn.execute('SELECT 1 FROM clients WHERE code=%s',(code,)).fetchone():
            raise HTTPException(409,'Workspace code is unavailable')
        conn.execute('''INSERT INTO client_applications(id,code,company_name,contact_name,contact_email,contact_phone,notes)
            VALUES(%s,%s,%s,%s,%s,%s,%s)''',(id,code,data.company_name,data.contact_name,
            data.contact_email.lower(),data.contact_phone,data.notes))
        recipients=conn.execute("""SELECT DISTINCT u.email FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.active AND r.name='Super Admin'""").fetchall()
        draft=email_templates.application_received(data.company_name,data.contact_name,
            str(data.contact_email),data.contact_phone,data.notes,code,settings().app_origin)
        for recipient in recipients:
            enqueue_mail(conn,recipient['email'],draft.subject,draft.body,'signup_admin',10080)
        receipt=email_templates.application_pending(data.company_name)
        enqueue_mail(conn,str(data.contact_email),receipt.subject,receipt.body,'signup_received',10080)
        audit(conn,None,'client.application_received',{'application_id':str(id)})
    return {'id':id,'status':'pending','message':'Application received. A platform administrator will review it.'}

@app.get('/applications')
def applications(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'clients.read')
    if user['code']!='platform': raise HTTPException(403,'Platform access required')
    with master() as conn:
        return conn.execute('''SELECT id,code,company_name,contact_name,contact_email,contact_phone,notes,status,
            client_id,created_at,reviewed_at FROM client_applications ORDER BY created_at DESC,id LIMIT %s OFFSET %s''',
            (limit,offset)).fetchall()

@app.post('/applications/{id}/approve',status_code=202)
def approve_application(id:uuid.UUID,user=Depends(principal)):
    require(user,'clients.write')
    if user['code']!='platform': raise HTTPException(403,'Platform access required')
    with master() as conn:
        locked_actor(conn,user,'clients.write')
        row=conn.execute('SELECT * FROM client_applications WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not row or row['status']!='pending': raise HTTPException(409,'Application is not pending')
        if conn.execute('SELECT 1 FROM clients WHERE code=%s',(row['code'],)).fetchone():
            raise HTTPException(409,'Workspace code is unavailable')
        client_id=uuid.uuid4(); db='gm_'+client_id.hex
        conn.execute('INSERT INTO clients(id,code,name,db_name,db_user,db_password,admin_email) VALUES(%s,%s,%s,%s,%s,%s,%s)',
            (client_id,row['code'],row['company_name'],db,db,encrypt(secrets.token_urlsafe(36)),row['contact_email']))
        conn.execute("UPDATE client_applications SET status='approved',client_id=%s,reviewed_by=%s,reviewed_at=now() WHERE id=%s",
            (client_id,user['id'],id))
        audit(conn,user['id'],'client.application_approved',{'application_id':str(id),'client_id':str(client_id)})
    queue('provision').enqueue('app.jobs.provision',str(client_id),job_id=str(client_id),result_ttl=0)
    return {'id':client_id,'status':'pending'}

@app.post('/applications/{id}/reject')
def reject_application(id:uuid.UUID,user=Depends(principal)):
    require(user,'clients.write')
    if user['code']!='platform': raise HTTPException(403,'Platform access required')
    with master() as conn:
        locked_actor(conn,user,'clients.write')
        row=conn.execute('SELECT status,company_name,contact_email FROM client_applications WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not row or row['status']!='pending': raise HTTPException(409,'Application is not pending')
        conn.execute("UPDATE client_applications SET status='rejected',reviewed_by=%s,reviewed_at=now() WHERE id=%s",(user['id'],id))
        draft=email_templates.application_declined(row['company_name'])
        enqueue_mail(conn,row['contact_email'],draft.subject,draft.body,'signup_rejected',10080)
        audit(conn,user['id'],'client.application_rejected',{'application_id':str(id)})
    return {'status':'rejected'}

@app.get('/auth/me')
def me(user=Depends(principal)):
    return {k:v for k,v in user.items() if k!='token_hash'}

@app.post('/auth/logout')
def logout(response:Response,user=Depends(principal)):
    with scope(user['code']) as conn:
        conn.execute('DELETE FROM sessions WHERE token_hash=%s',(user['token_hash'],)); audit(conn,user['id'],'auth.logout')
    response.delete_cookie('gm_session',path='/')
    return {'ok':True}

@app.get('/sessions')
def sessions(user=Depends(principal)):
    with scope(user['code']) as conn:
        return conn.execute('SELECT created_at,expires_at,token_hash=%s AS current FROM sessions WHERE user_id=%s AND expires_at>now()',
            (user['token_hash'],user['id'])).fetchall()

@app.post('/sessions/revoke-others')
def revoke(user=Depends(principal)):
    with scope(user['code']) as conn:
        conn.execute('DELETE FROM sessions WHERE user_id=%s AND token_hash<>%s',(user['id'],user['token_hash']))
        audit(conn,user['id'],'auth.sessions_revoked')
    return {'ok':True}

@app.get('/clients')
def clients(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'clients.read')
    with master() as conn:
        return conn.execute('SELECT id,code,name,status,admin_email,plan,max_users,licence_expires_at,created_at FROM clients ORDER BY created_at DESC,id LIMIT %s OFFSET %s',(limit,offset)).fetchall()

@app.post('/clients',status_code=202)
def create_client(data:Client,user=Depends(principal)):
    require(user,'clients.write')
    if data.code=='platform': raise HTTPException(422,'Reserved workspace code')
    id=uuid.uuid4(); db='gm_'+id.hex
    with master() as conn:
        conn.execute('INSERT INTO clients(id,code,name,db_name,db_user,db_password,admin_email) VALUES(%s,%s,%s,%s,%s,%s,%s)',
            (id,data.code,data.name,db,db,encrypt(secrets.token_urlsafe(36)),data.admin_email.lower()))
        audit(conn,user['id'],'client.requested',{'client_id':str(id)})
    queue('provision').enqueue('app.jobs.provision',str(id),job_id=str(id),result_ttl=0)
    return {'id':id,'status':'pending'}

@app.post('/clients/{id}/retry',status_code=202)
def retry_client(id:uuid.UUID,user=Depends(principal)):
    require(user,'clients.write')
    with master() as conn:
        row=conn.execute('SELECT status FROM clients WHERE id=%s',(id,)).fetchone()
        if not row or row['status'] not in ('pending','failed'): raise HTTPException(409,'Client is not awaiting provisioning')
        audit(conn,user['id'],'client.retry',{'client_id':str(id)})
    queue('provision').enqueue('app.jobs.provision',str(id),result_ttl=0)
    return {'status':'pending'}

@app.get('/roles')
def roles(user=Depends(principal)):
    require(user,'roles.read')
    with scope(user['code']) as conn: return conn.execute('SELECT * FROM roles ORDER BY name').fetchall()

@app.get('/permissions')
def permissions(user=Depends(principal)):
    require(user,'roles.read'); return user['permissions']

@app.post('/roles',status_code=201)
def create_role(data:Role,user=Depends(principal)):
    require(user,'roles.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'roles.write')
        if not set(data.permissions)<=set(actor['permissions']) or not set(data.permissions)<=set(allowed_permissions(user['code'])):
            raise HTTPException(422,'Permissions exceed allowed scope')
        id=uuid.uuid4(); conn.execute('INSERT INTO roles VALUES(%s,%s,%s,false)',(id,data.name,sorted(set(data.permissions))))
        audit(conn,user['id'],'role.created',{'role_id':str(id)})
    return {'id':id}

@app.get('/users')
def users(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'users.read')
    with scope(user['code']) as conn:
        return conn.execute('SELECT u.id,u.email,u.name,u.active,u.role_id,r.name AS role FROM users u JOIN roles r ON r.id=u.role_id ORDER BY u.created_at DESC,u.id LIMIT %s OFFSET %s',(limit,offset)).fetchall()

@app.post('/users',status_code=201)
def create_user(data:User,user=Depends(principal)):
    require(user,'users.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'users.write')
        permitted_role(conn,data.role_id,actor)
        check_seats(conn,user['code'])
        id=uuid.uuid4()
        conn.execute('INSERT INTO users(id,email,name,password_hash,role_id) VALUES(%s,%s,%s,%s,%s)',(id,data.email.lower(),data.name,hasher.hash(data.password),data.role_id))
        audit(conn,user['id'],'user.created',{'user_id':str(id)})
    return {'id':id}

@app.put('/settings/smtp')
def smtp(data:SMTP,user=Depends(principal)):
    require(user,'settings.write')
    if not data.tls and not settings().allow_insecure_smtp: raise HTTPException(422,'TLS is required')
    value=data.model_dump()
    with scope(user['code']) as conn:
        old=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        if not value['password'] and not old: raise HTTPException(422,'SMTP password is required for initial setup')
        value['password']=encrypt(value['password']) if value['password'] else old['value']['password']
        conn.execute("INSERT INTO settings VALUES('smtp',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(Jsonb(value),))
        audit(conn,user['id'],'settings.smtp_updated',{'workspace':user['code']})
    return {'ok':True}

@app.get('/audit')
def logs(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'audit.read')
    with scope(user['code']) as conn: return conn.execute('SELECT * FROM audit_logs ORDER BY id DESC LIMIT %s OFFSET %s',(limit,offset)).fetchall()

@app.get('/search')
def global_search(q:str=Query(min_length=2,max_length=80),user=Depends(principal)):
    pattern='%'+q.strip()+'%'
    if len(q.strip())<2: raise HTTPException(422,'Enter at least two characters')
    sections=[]
    if user['code']=='platform':
        if 'clients.read' in user['permissions']:
            with master() as conn:
                rows=conn.execute("SELECT id,name,code AS detail FROM clients WHERE status<>'failed' AND (name ILIKE %s OR code ILIKE %s OR admin_email ILIKE %s) ORDER BY name LIMIT 8",(pattern,pattern,pattern)).fetchall()
            sections.extend({'page':'Clients','title':r['name'],'detail':r['detail']} for r in rows)
    with scope(user['code']) as conn:
        if 'users.read' in user['permissions']:
            rows=conn.execute('SELECT id,name,email AS detail FROM users WHERE name ILIKE %s OR email ILIKE %s ORDER BY name LIMIT 8',(pattern,pattern)).fetchall()
            sections.extend({'page':'Users','title':r['name'],'detail':r['detail']} for r in rows)
        if 'roles.read' in user['permissions']:
            rows=conn.execute('SELECT id,name FROM roles WHERE name ILIKE %s ORDER BY name LIMIT 5',(pattern,)).fetchall()
            sections.extend({'page':'Roles','title':r['name'],'detail':''} for r in rows)
        if user['code']!='platform':
            for permission,table,page,kind in [('fleet.read','buses','Buses','Bus'),('fleet.read','drivers','Drivers','Driver'),('fleet.read','devices','Devices','Bus computer'),('routes.read','routes','Routes & stops','Route'),('routes.read','stops','Routes & stops','Stop')]:
                if permission not in user['permissions']: continue
                rows=conn.execute(f'SELECT id,name FROM {table} WHERE name ILIKE %s ORDER BY name LIMIT 5',(pattern,)).fetchall()
                sections.extend({'page':page,'title':r['name'],'detail':kind} for r in rows)
    return sections[:30]

@app.get('/dashboard')
def dashboard(user=Depends(principal)):
    require(user,'dashboard.read')
    with scope(user['code']) as conn:
        counts={key:conn.execute('SELECT count(*) AS n FROM '+key).fetchone()['n'] for key in ('users','roles')}
        counts['sessions']=conn.execute('SELECT count(*) AS n FROM sessions WHERE expires_at>now()').fetchone()['n']
        insights={}
        if user['code']=='platform':
            counts['clients']=conn.execute('SELECT count(*) AS n FROM clients').fetchone()['n']
            insights=conn.execute('''SELECT
                count(*) FILTER (WHERE status='active') AS active_clients,
                count(*) FILTER (WHERE status='pending') AS pending_clients,
                count(*) FILTER (WHERE status='suspended') AS suspended_clients
                FROM clients''').fetchone()
            insights['pending_applications']=conn.execute("SELECT count(*) AS n FROM client_applications WHERE status='pending'").fetchone()['n']
        if user['code']!='platform' and 'fleet.read' in user['permissions']:
            for table in ('buses','drivers','devices'):
                clause=' WHERE deleted_at IS NULL' if table=='devices' else ''
                counts[table]=conn.execute('SELECT count(*) AS n FROM '+table+clause).fetchone()['n']
            insights=conn.execute('''SELECT
                count(*) FILTER (WHERE b.status='active' AND b.route_id IS NOT NULL
                  AND a.driver_id IS NOT NULL AND a.device_id IS NOT NULL) AS ready_buses,
                count(*) FILTER (WHERE b.status='active' AND (b.route_id IS NULL
                  OR a.driver_id IS NULL OR a.device_id IS NULL)) AS needs_setup
                FROM buses b LEFT JOIN bus_assignments a ON a.bus_id=b.id AND a.ended_at IS NULL''').fetchone()
            insights['online_devices']=conn.execute("SELECT count(*) AS n FROM devices WHERE active AND deleted_at IS NULL AND last_seen_at>now()-interval '90 seconds'").fetchone()['n']
            insights['active_trips']=conn.execute('SELECT count(*) AS n FROM device_trips WHERE ended_at IS NULL').fetchone()['n']
            if 'routes.read' in user['permissions']:
                insights['routes']=conn.execute('SELECT count(*) AS n FROM routes').fetchone()['n']
                insights['stops']=conn.execute('SELECT count(*) AS n FROM stops').fetchone()['n']
    return {'counts':counts,'insights':insights,'phase':'Fleet','fleet_available':True}
