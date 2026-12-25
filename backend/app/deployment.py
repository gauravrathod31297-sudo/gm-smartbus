"""Release links and audited delivery to known workspace recipients."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field, HttpUrl, field_validator, model_validator
from typing import Literal
from psycopg.types.json import Jsonb
from .db import master, scope
from .mail import enqueue_mail
from . import email_templates
from .security import principal, require, audit, rate_limit, hasher
from .fleet import fleet_scope, device_scope

router = APIRouter()


class Artifact(BaseModel):
    url: HttpUrl
    version: str = Field(min_length=1, max_length=50)
    sha256: str = Field(pattern=r'^[a-fA-F0-9]{64}$')
    action: Literal['update', 'rollback'] = 'update'
    build_code: int | None = Field(default=None, ge=1)

    @field_validator('url')
    @classmethod
    def public_https(cls, value):
        if value.scheme != 'https' or value.host in ('localhost', '127.0.0.1') or value.username or value.password:
            raise ValueError('A public HTTPS link is required')
        return value


class Releases(BaseModel):
    android: Artifact | None = None
    linux: Artifact | None = None
    admin_platform: Artifact | None = None
    admin_client: Artifact | None = None
    admin_linux_platform: Artifact | None = None
    admin_linux_client: Artifact | None = None
    admin_windows_platform: Artifact | None = None
    admin_windows_client: Artifact | None = None

    @model_validator(mode='after')
    def rollback_is_installable(self):
        if (self.admin_platform and self.admin_platform.build_code is None) or (self.admin_client and self.admin_client.build_code is None):
            raise ValueError('Admin APK releases need a build code')
        for artifact in (self.android, self.admin_platform, self.admin_client):
            if artifact and artifact.action == 'rollback' and artifact.build_code is None:
                raise ValueError('Android rollback needs a new, higher APK build code')
        return self


class SendLinks(BaseModel):
    recipient: EmailStr


class DeactivationPassword(BaseModel):
    password: str = Field(min_length=12, max_length=128)


@router.get('/deployment/device-security')
def device_security(workspace: str | None = None, user=Depends(principal)):
    with fleet_scope(user, workspace, True) as (conn, _):
        row = conn.execute("SELECT value FROM settings WHERE key='device_deactivation_password'").fetchone()
        return {'configured': bool(row)}


@router.put('/deployment/device-security')
def update_device_security(data: DeactivationPassword, workspace: str | None = None, user=Depends(principal)):
    require(user, 'settings.write')
    with fleet_scope(user, workspace, True) as (conn, _):
        conn.execute("INSERT INTO settings(key,value) VALUES('device_deactivation_password',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (Jsonb({'hash': hasher.hash(data.password)}),))
        audit(conn, user['id'], 'deployment.device_password_reset')
    return {'ok': True}


def current_releases(conn):
    row = conn.execute("SELECT value FROM settings WHERE key='deployment_releases'").fetchone()
    return Releases.model_validate(row['value'] if row else {})


@router.get('/deployment')
def deployment(user=Depends(principal)):
    require(user, 'fleet.read')
    with master() as conn:
        return current_releases(conn).model_dump(mode='json', exclude_unset=True)


@router.get('/deployment/admin-releases')
def admin_app_releases():
    """Public metadata used by admin APKs before sign-in; no tenant data."""
    with master() as conn:
        releases = current_releases(conn)
    return {
        'platform': releases.admin_platform.model_dump(mode='json', exclude_unset=True) if releases.admin_platform else None,
        'client': releases.admin_client.model_dump(mode='json', exclude_unset=True) if releases.admin_client else None,
        'linux_platform': releases.admin_linux_platform.model_dump(mode='json', exclude_unset=True) if releases.admin_linux_platform else None,
        'linux_client': releases.admin_linux_client.model_dump(mode='json', exclude_unset=True) if releases.admin_linux_client else None,
        'windows_platform': releases.admin_windows_platform.model_dump(mode='json', exclude_unset=True) if releases.admin_windows_platform else None,
        'windows_client': releases.admin_windows_client.model_dump(mode='json', exclude_unset=True) if releases.admin_windows_client else None,
    }


@router.get('/deployment/public-downloads')
def public_downloads():
    """Public, client-safe download metadata for the OS recommendation prompt."""
    with master() as conn:
        releases = current_releases(conn)
    # Never expose platform-admin builds or internal device release channels here.
    return {
        'android': releases.admin_client.model_dump(mode='json', exclude_unset=True) if releases.admin_client else None,
        'ubuntu': releases.admin_linux_client.model_dump(mode='json', exclude_unset=True) if releases.admin_linux_client else None,
        'windows': releases.admin_windows_client.model_dump(mode='json', exclude_unset=True) if releases.admin_windows_client else None,
    }


@router.get('/device/release/android')
def device_android_release(request: Request):
    """Published pilot metadata for an activated Android device's update prompt."""
    with device_scope(request) as (_, device, _):
        if device['platform'] != 'android':
            raise HTTPException(403, 'Android release is for Android devices')
    with master() as conn:
        release = current_releases(conn).android
    return release.model_dump(mode='json', exclude_unset=True) if release else {'version': '', 'url': '', 'sha256': ''}


@router.get('/device/release/linux')
def device_linux_release(request: Request):
    """Published Linux installer metadata for an activated bus device."""
    with device_scope(request) as (_, device, _):
        if device['platform'] != 'linux':
            raise HTTPException(403, 'Linux release is for Linux devices')
    with master() as conn:
        release = current_releases(conn).linux
    return release.model_dump(mode='json', exclude_unset=True) if release else {'version': '', 'url': '', 'sha256': ''}


@router.put('/deployment')
def update_deployment(data: Releases, user=Depends(principal)):
    if user['code'] != 'platform':
        raise HTTPException(403, 'Only the platform administrator can publish release links')
    require(user, 'settings.write')
    with master() as conn:
        conn.execute("INSERT INTO settings(key,value) VALUES('deployment_releases',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     (Jsonb(data.model_dump(mode='json', exclude_unset=True)),))
        audit(conn, user['id'], 'deployment.links_updated',
              {'android': data.android is not None, 'linux': data.linux is not None,
               'admin_platform': data.admin_platform is not None, 'admin_client': data.admin_client is not None,
               'admin_linux_platform': data.admin_linux_platform is not None,
               'admin_linux_client': data.admin_linux_client is not None,
               'admin_windows_platform': data.admin_windows_platform is not None,
               'admin_windows_client': data.admin_windows_client is not None})
    return {'ok': True}


@router.get('/deployment/recipients')
def deployment_recipients(user=Depends(principal)):
    require(user, 'settings.write')
    if user['code'] == 'platform':
        with master() as conn:
            rows = conn.execute("SELECT code,name,admin_email FROM clients WHERE status='active' AND licence_expires_at>now() ORDER BY name LIMIT 500").fetchall()
        return [{'email': row['admin_email'], 'label': f"{row['name']} ({row['code']})"} for row in rows]
    with scope(user['code']) as conn:
        rows = conn.execute('SELECT email,name FROM users WHERE active ORDER BY name LIMIT 500').fetchall()
    return [{'email': row['email'], 'label': row['name']} for row in rows]


@router.post('/deployment/email', status_code=202)
def email_deployment_links(data: SendLinks, user=Depends(principal)):
    require(user, 'settings.write')
    recipient = str(data.recipient).lower()
    rate_limit('deployment-mail:' + user['code'] + ':' + str(user['id']), 5, 3600)
    with master() as conn:
        releases = current_releases(conn)
        if not releases.android and not releases.linux and not releases.admin_client:
            raise HTTPException(409, 'Publish a release link before sending email')
        if user['code'] == 'platform':
            approved = conn.execute("SELECT 1 FROM clients WHERE lower(admin_email)=%s AND status='active' AND licence_expires_at>now() LIMIT 1", (recipient,)).fetchone()
            if not approved:
                raise HTTPException(403, 'Choose an active client administrator')
    artifacts = []
    for title, artifact in [('Android driver app', releases.android), ('Linux bus device agent', releases.linux),
                            ('Client Admin Android app', releases.admin_client),
                            ('Client Admin Ubuntu PC', releases.admin_linux_client),
                            ('Client Admin Windows PC', releases.admin_windows_client)]:
        if artifact:
            artifacts.append((title, artifact.version, str(artifact.url), artifact.sha256.lower()))
    draft = email_templates.deployment_links(artifacts)
    with scope(user['code']) as conn:
        if user['code'] != 'platform':
            approved = conn.execute('SELECT 1 FROM users WHERE lower(email)=%s AND active LIMIT 1', (recipient,)).fetchone()
            if not approved:
                raise HTTPException(403, 'Choose an active user in your workspace')
        mail_id = enqueue_mail(conn, recipient, draft.subject, draft.body, 'deployment_links', 60 * 24 * 7)
        audit(conn, user['id'], 'deployment.links_queued', {'mail_id': str(mail_id), 'recipient': recipient})
    return {'id': mail_id, 'status': 'queued'}
