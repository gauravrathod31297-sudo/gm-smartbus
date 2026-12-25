import uuid
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field, AwareDatetime, field_validator
from psycopg.types.json import Jsonb
from .db import master, scope
from .security import principal, require, audit
from .schema import PERMISSIONS, allowed_permissions
from . import email_templates

router=APIRouter()

def locked_actor(conn, user, permission):
    # All role/user mutations take this lock before checking authority or the last admin.
    conn.execute('SELECT pg_advisory_xact_lock(2002)')
    actor=conn.execute('''SELECT u.id,r.permissions FROM users u JOIN roles r ON r.id=u.role_id
        JOIN sessions s ON s.user_id=u.id WHERE u.id=%s AND u.active AND s.token_hash=%s AND s.expires_at>now()''',
        (user['id'],user['token_hash'])).fetchone()
    if not actor: raise HTTPException(401,'Session expired')
    require(actor,permission)
    return actor

def permitted_role(conn, role_id, actor):
    role=conn.execute('SELECT * FROM roles WHERE id=%s',(role_id,)).fetchone()
    if not role or not set(role['permissions'])<=set(actor['permissions']):
        raise HTTPException(403,'Role exceeds your authority')
    return role

def check_seats(conn,code):
    if code=='platform': return
    with master() as control:
        limit=control.execute('SELECT max_users FROM clients WHERE code=%s',(code,)).fetchone()['max_users']
    count=conn.execute('SELECT count(*) AS n FROM users WHERE active').fetchone()['n']
    if count>=limit: raise HTTPException(409,'Active user limit reached. Contact your platform administrator.')

class UserUpdate(BaseModel):
    name: str = Field(min_length=2,max_length=100)
    role_id: uuid.UUID
    active: bool

@router.patch('/users/{id}')
def update_user(id:uuid.UUID,data:UserUpdate,user=Depends(principal)):
    require(user,'users.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'users.write')
        target=conn.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not target: raise HTTPException(404,'User not found')
        old_role=permitted_role(conn,target['role_id'],actor)
        new_role=permitted_role(conn,data.role_id,actor)
        admin='Super Admin' if user['code']=='platform' else 'Client Admin'
        removing=target['active'] and old_role['system'] and old_role['name']==admin and (not data.active or new_role['id']!=old_role['id'])
        if removing:
            admins=conn.execute('SELECT count(*) AS n FROM users WHERE active AND role_id=%s',(old_role['id'],)).fetchone()['n']
            if admins<=1: raise HTTPException(409,'Keep at least one active administrator')
        if data.active and not target['active']: check_seats(conn,user['code'])
        conn.execute('UPDATE users SET name=%s,role_id=%s,active=%s WHERE id=%s',(data.name,data.role_id,data.active,id))
        if not data.active or target['role_id']!=data.role_id:
            conn.execute('DELETE FROM sessions WHERE user_id=%s',(id,))
            conn.execute('UPDATE challenges SET used=true WHERE user_id=%s',(id,))
        audit(conn,user['id'],'user.updated',{'user_id':str(id),'active':data.active,'role_id':str(data.role_id)})
    return {'ok':True}

@router.delete('/users/{id}')
def delete_user(id:uuid.UUID,user=Depends(principal)):
    require(user,'users.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'users.write')
        if id==user['id']: raise HTTPException(409,'You cannot delete your own account')
        target=conn.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not target: raise HTTPException(404,'User not found')
        role=permitted_role(conn,target['role_id'],actor)
        admin='Super Admin' if user['code']=='platform' else 'Client Admin'
        if target['active'] and role['system'] and role['name']==admin:
            count=conn.execute('SELECT count(*) AS n FROM users WHERE active AND role_id=%s',(role['id'],)).fetchone()['n']
            if count<=1: raise HTTPException(409,'Keep at least one active administrator')
        conn.execute('DELETE FROM sessions WHERE user_id=%s',(id,))
        conn.execute('DELETE FROM challenges WHERE user_id=%s',(id,))
        conn.execute('DELETE FROM users WHERE id=%s',(id,))
        audit(conn,user['id'],'user.deleted',{'user_id':str(id)})
    return {'ok':True}

@router.post('/users/{id}/reset',status_code=202)
def send_user_reset(id:uuid.UUID,user=Depends(principal)):
    require(user,'users.write')
    from .security import rate_limit, challenge_digest, reset_otp
    from datetime import timedelta
    import secrets
    rate_limit('admin-reset:'+user['code']+':'+str(id),3,3600)
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'users.write')
        target=conn.execute('SELECT * FROM users WHERE id=%s AND active FOR UPDATE',(id,)).fetchone()
        if not target: raise HTTPException(404,'Active user not found')
        permitted_role(conn,target['role_id'],actor)
        challenge_id=uuid.uuid4(); token=reset_otp()
        conn.execute("UPDATE challenges SET used=true WHERE user_id=%s AND purpose='reset'",(id,))
        conn.execute('INSERT INTO challenges(id,user_id,purpose,token_hash,expires_at) VALUES(%s,%s,%s,%s,%s)',
            (challenge_id,id,'reset',challenge_digest(challenge_id,token),datetime.now(timezone.utc)+timedelta(minutes=10)))
        from .mail import enqueue_mail
        from .config import settings
        from urllib.parse import urlencode
        link=settings().app_origin+'/?'+urlencode({'reset':str(challenge_id),'workspace':user['code'],'email':target['email']})
        draft=email_templates.administrator_reset(token,link)
        enqueue_mail(conn,target['email'],draft.subject,draft.body,'reset',10)
        audit(conn,user['id'],'auth.admin_reset_requested',{'user_id':str(id)})
    return {'ok':True}

@router.get('/clients/{id}/admins')
def client_administrators(id:uuid.UUID,user=Depends(principal)):
    if user['code']!='platform': raise HTTPException(403,'Platform administrator required')
    require(user,'clients.read')
    with master() as conn:
        client=conn.execute("SELECT code FROM clients WHERE id=%s AND status='active'",(id,)).fetchone()
    if not client: raise HTTPException(404,'Active client not found')
    with scope(client['code']) as conn:
        return conn.execute('''SELECT u.id,u.name,u.email FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.active AND r.name='Client Admin' ORDER BY u.created_at,u.id''').fetchall()

@router.post('/clients/{id}/admins/{admin_id}/reset',status_code=202)
def reset_client_administrator(id:uuid.UUID,admin_id:uuid.UUID,user=Depends(principal)):
    if user['code']!='platform': raise HTTPException(403,'Platform administrator required')
    require(user,'clients.write')
    from .security import rate_limit, challenge_digest, reset_otp
    from datetime import timedelta
    import secrets
    from urllib.parse import urlencode
    from .mail import enqueue_mail
    from .config import settings
    rate_limit('platform-client-reset:'+str(admin_id),3,3600)
    with master() as control:
        client=control.execute("SELECT code FROM clients WHERE id=%s AND status='active'",(id,)).fetchone()
    if not client: raise HTTPException(404,'Active client not found')
    with scope(client['code']) as conn:
        target=conn.execute('''SELECT u.id,u.email FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.id=%s AND u.active AND r.name='Client Admin' FOR UPDATE OF u''',(admin_id,)).fetchone()
        if not target: raise HTTPException(404,'Active client administrator not found')
        challenge_id=uuid.uuid4();token=reset_otp()
        conn.execute("UPDATE challenges SET used=true WHERE user_id=%s AND purpose='reset'",(admin_id,))
        conn.execute('INSERT INTO challenges(id,user_id,purpose,token_hash,expires_at) VALUES(%s,%s,%s,%s,%s)',
            (challenge_id,admin_id,'reset',challenge_digest(challenge_id,token),datetime.now(timezone.utc)+timedelta(minutes=10)))
        link=settings().app_origin+'/?'+urlencode({'reset':str(challenge_id),'workspace':client['code'],'email':target['email']})
        draft=email_templates.administrator_reset(token,link)
        enqueue_mail(conn,target['email'],draft.subject,draft.body,'reset',10)
        audit(conn,user['id'],'auth.platform_client_reset_requested',{'client_id':str(id),'user_id':str(admin_id)})
    return {'ok':True,'message':'Password reset email queued for the selected client administrator'}

class RoleUpdate(BaseModel):
    name: str = Field(min_length=2,max_length=80)
    permissions: list[str]

@router.patch('/roles/{id}')
def update_role(id:uuid.UUID,data:RoleUpdate,user=Depends(principal)):
    require(user,'roles.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'roles.write')
        role=permitted_role(conn,id,actor)
        if role['system']: raise HTTPException(409,'Built-in roles cannot be edited')
        if not set(data.permissions)<=set(actor['permissions']) or not set(data.permissions)<=set(allowed_permissions(user['code'])):
            raise HTTPException(403,'Permissions exceed your authority')
        conn.execute('UPDATE roles SET name=%s,permissions=%s WHERE id=%s',(data.name,sorted(set(data.permissions)),id))
        conn.execute('DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE role_id=%s)',(id,))
        audit(conn,user['id'],'role.updated',{'role_id':str(id)})
    return {'ok':True}

@router.delete('/roles/{id}')
def delete_role(id:uuid.UUID,user=Depends(principal)):
    require(user,'roles.write')
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'roles.write')
        role=permitted_role(conn,id,actor)
        if role['system']: raise HTTPException(409,'Built-in roles cannot be deleted')
        if conn.execute('SELECT 1 FROM users WHERE role_id=%s LIMIT 1',(id,)).fetchone():
            raise HTTPException(409,'Reassign all users before deleting this role')
        conn.execute('DELETE FROM roles WHERE id=%s',(id,))
        audit(conn,user['id'],'role.deleted',{'role_id':str(id)})
    return {'ok':True}

class ClientStatus(BaseModel):
    status: Literal['active','suspended']

class ClientDetails(BaseModel):
    name: str = Field(min_length=2,max_length=150)
    admin_email: EmailStr

@router.patch('/clients/{id}')
def update_client_details(id:uuid.UUID,data:ClientDetails,user=Depends(principal)):
    require(user,'clients.write')
    with master() as conn:
        locked_actor(conn,user,'clients.write')
        row=conn.execute('SELECT id,status FROM clients WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not row: raise HTTPException(404,'Client not found')
        if row['status'] not in ('active','suspended'):
            raise HTTPException(409,'Finish provisioning before editing company details')
        conn.execute('UPDATE clients SET name=%s,admin_email=%s WHERE id=%s',
            (data.name.strip(),data.admin_email.lower(),id))
        audit(conn,user['id'],'client.details_updated',{'client_id':str(id)})
    return {'ok':True}

@router.patch('/clients/{id}/status')
def client_status(id:uuid.UUID,data:ClientStatus,user=Depends(principal)):
    require(user,'clients.write')
    with master() as conn:
        locked_actor(conn,user,'clients.write')
        client=conn.execute('SELECT * FROM clients WHERE id=%s FOR UPDATE',(id,)).fetchone()
        if not client: raise HTTPException(404,'Client not found')
        if client['status'] not in ('active','suspended'): raise HTTPException(409,'Finish provisioning first')
        # Clear authentication material on suspension; old sessions never revive on reactivation.
        if data.status=='suspended':
            import psycopg
            from .db import tenant_dsn
            with psycopg.connect(tenant_dsn(client)) as tenant:
                tenant.execute('DELETE FROM sessions')
                tenant.execute('UPDATE devices SET token_hash=NULL,token_expires_at=NULL,activation_hash=NULL,activation_expires_at=NULL,last_seen_at=NULL,battery_percent=NULL,gps_enabled=NULL,app_version=NULL')
                tenant.execute('UPDATE challenges SET used=true')
                tenant.execute("UPDATE mail_outbox SET status='expired' WHERE status='pending'")
        conn.execute('UPDATE clients SET status=%s WHERE id=%s',(data.status,id))
        audit(conn,user['id'],'client.'+data.status,{'client_id':str(id)})
    return {'ok':True}

class Licence(BaseModel):
    plan: str = Field(min_length=2,max_length=80)
    expires_at: AwareDatetime
    max_users: int = Field(ge=1,le=100000)

@router.put('/clients/{id}/licence')
def set_licence(id:uuid.UUID,data:Licence,user=Depends(principal)):
    require(user,'clients.write')
    with master() as conn:
        locked_actor(conn,user,'clients.write')
        row=conn.execute('UPDATE clients SET plan=%s,licence_expires_at=%s,max_users=%s WHERE id=%s RETURNING id',
            (data.plan,data.expires_at,data.max_users,id)).fetchone()
        if not row: raise HTTPException(404,'Client not found')
        audit(conn,user['id'],'licence.updated',{'client_id':str(id),'plan':data.plan,'max_users':data.max_users,'expires_at':data.expires_at.isoformat()})
    return {'ok':True}

@router.get('/licence')
def licence(user=Depends(principal)):
    require(user,'licences.read')
    if user['code']=='platform':
        with master() as conn:
            counts=conn.execute('''SELECT count(*) AS total,
                count(*) FILTER (WHERE status='active' AND licence_expires_at>now()) AS valid,
                count(*) FILTER (WHERE status='active' AND licence_expires_at>now() AND licence_expires_at<=now()+interval '30 days') AS expiring,
                count(*) FILTER (WHERE licence_expires_at<=now()) AS expired
                FROM clients''').fetchone()
        return {'plan':'Platform','max_users':None,'licence_expires_at':None,'portfolio':dict(counts)}
    with master() as conn:
        record=conn.execute('SELECT plan,max_users,licence_expires_at,status FROM clients WHERE code=%s',(user['code'],)).fetchone()
    if not record: raise HTTPException(404,'Client not found')
    with scope(user['code']) as conn:
        active_users=conn.execute('SELECT count(*) AS value FROM users WHERE active').fetchone()['value']
    expiry=record['licence_expires_at']
    days_remaining=max(0,(expiry-datetime.now(timezone.utc)).days) if expiry else None
    return {**record,'active_users':active_users,'available_seats':max(0,record['max_users']-active_users),
            'days_remaining':days_remaining,'valid':record['status']=='active' and bool(expiry and expiry>datetime.now(timezone.utc))}


@router.get('/licence/clients')
def licence_clients(user=Depends(principal)):
    require(user,'clients.read')
    if user['code']!='platform': raise HTTPException(403,'Platform licence management only')
    with master() as conn:
        rows=conn.execute('''SELECT id,name,code,status,plan,max_users,licence_expires_at
            FROM clients ORDER BY licence_expires_at ASC,name ASC LIMIT 500''').fetchall()
    return rows

class Branding(BaseModel):
    display_name: str = Field(min_length=2,max_length=80)
    accent_color: str = Field(pattern=r'^#[0-9a-fA-F]{6}$',default='#059669')
    support_email: EmailStr | None = None

@router.get('/settings/branding')
def branding(user=Depends(principal)):
    with scope(user['code']) as conn:
        row=conn.execute("SELECT value FROM settings WHERE key='branding'").fetchone()
    return row['value'] if row else {'display_name':'GM SmartBus','accent_color':'#059669','support_email':None}

@router.put('/settings/branding')
def set_branding(data:Branding,user=Depends(principal)):
    require(user,'settings.write')
    with scope(user['code']) as conn:
        conn.execute("INSERT INTO settings VALUES('branding',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(Jsonb(data.model_dump(mode='json')),))
        audit(conn,user['id'],'settings.branding_updated')
    return {'ok':True}

class Preferences(BaseModel):
    email_notifications: bool = False
    trip_alerts: bool = False
    device_alerts: bool = False

class AnnouncementSettings(BaseModel):
    languages: list[Literal['en','hi','mr','gu']] = ['en','hi','mr','gu']
    @field_validator('languages')
    @classmethod
    def valid_languages(cls,value):
        if not value or len(value)!=len(set(value)) or len(value)>4:
            raise ValueError('Choose one to four different languages')
        return value

@router.get('/settings/announcements')
def announcement_settings(user=Depends(principal)):
    require(user,'announcements.read')
    with scope(user['code']) as conn:
        row=conn.execute("SELECT value FROM settings WHERE key='announcements'").fetchone()
    return row['value'] if row else AnnouncementSettings().model_dump()

@router.put('/settings/announcements')
def set_announcement_settings(data:AnnouncementSettings,user=Depends(principal)):
    require(user,'announcements.write')
    with scope(user['code']) as conn:
        locked_actor(conn,user,'announcements.write')
        conn.execute("INSERT INTO settings VALUES('announcements',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(Jsonb(data.model_dump()),))
        audit(conn,user['id'],'settings.announcements_updated',{'languages':data.languages})
    return {'ok':True}

@router.get('/notifications/preferences')
def preferences(user=Depends(principal)):
    with scope(user['code']) as conn:
        row=conn.execute('SELECT value FROM settings WHERE key=%s',('notifications:'+str(user['id']),)).fetchone()
    return row['value'] if row else Preferences().model_dump()

@router.put('/notifications/preferences')
def set_preferences(data:Preferences,user=Depends(principal)):
    with scope(user['code']) as conn:
        conn.execute('INSERT INTO settings VALUES(%s,%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
            ('notifications:'+str(user['id']),Jsonb(data.model_dump())))
        audit(conn,user['id'],'notifications.preferences_updated')
    return {'ok':True}

@router.get('/settings/smtp')
def get_smtp(user=Depends(principal)):
    require(user,'settings.write')
    if user['code']=='platform':
        from .config import settings
        s=settings()
        with master() as conn:
            row=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
        if row:
            return {**{k:v for k,v in row['value'].items() if k!='password'},'configured':True,'source':'dashboard'}
        return {'host':s.platform_smtp_host,'port':s.platform_smtp_port,'username':s.platform_smtp_user,
            'sender':s.platform_smtp_from,'tls':s.platform_smtp_tls,'configured':bool(s.platform_smtp_host),'source':'deployment'}
    with scope(user['code']) as conn:
        row=conn.execute("SELECT value FROM settings WHERE key='smtp'").fetchone()
    return {**{k:v for k,v in row['value'].items() if k!='password'},'configured':True} if row else {'configured':False}

@router.get('/mail')
def deliveries(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0),user=Depends(principal)):
    require(user,'settings.write')
    if user['code']!='platform': raise HTTPException(403,'Platform administrators manage email delivery')
    with scope(user['code']) as conn:
        return conn.execute('SELECT id,recipient,purpose,status,attempts,created_at,sent_at,last_error FROM mail_outbox ORDER BY created_at DESC,id LIMIT %s OFFSET %s',(limit,offset)).fetchall()

@router.post('/settings/smtp/test',status_code=202)
def test_smtp(user=Depends(principal)):
    require(user,'settings.write')
    from .security import rate_limit
    from .mail import enqueue_mail
    rate_limit('smtp-test:'+user['code'],3,60)
    with scope(user['code']) as conn:
        draft=email_templates.smtp_test()
        id=enqueue_mail(conn,user['email'],draft.subject,draft.body,'smtp_test',10)
        audit(conn,user['id'],'settings.smtp_test_queued',{'mail_id':str(id)})
    return {'id':id,'status':'pending'}

class Invite(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2,max_length=100)
    role_id: uuid.UUID

@router.post('/invitations',status_code=201)
def invite(data:Invite,user=Depends(principal)):
    import secrets
    from .security import hasher
    from .mail import enqueue_mail
    with scope(user['code']) as conn:
        actor=locked_actor(conn,user,'users.write')
        permitted_role(conn,data.role_id,actor)
        check_seats(conn,user['code'])
        id=uuid.uuid4()
        conn.execute('INSERT INTO users(id,email,name,password_hash,role_id) VALUES(%s,%s,%s,%s,%s)',
            (id,data.email.lower(),data.name,hasher.hash(secrets.token_urlsafe(48)),data.role_id))
        from .config import settings
        draft=email_templates.invitation(data.name,user['code'],settings().app_origin)
        enqueue_mail(conn,str(data.email),draft.subject,draft.body,'invitation',1440)
        audit(conn,user['id'],'user.invited',{'user_id':str(id)})
    return {'id':id}


@router.get('/roles/assignable')
def assignable_roles(user=Depends(principal)):
    require(user,'users.write')
    with scope(user['code']) as conn:
        rows=conn.execute('SELECT * FROM roles ORDER BY name').fetchall()
    return [r for r in rows if set(r['permissions'])<=set(user['permissions'])]
