import hashlib, hmac, secrets, uuid
from datetime import datetime, timezone, timedelta
from pwdlib import PasswordHash
from psycopg.types.json import Jsonb
from fastapi import HTTPException, Request
from redis import Redis
from .config import settings
from .db import scope

hasher = PasswordHash.recommended()
DUMMY = hasher.hash(secrets.token_urlsafe(32))
def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def challenge_digest(challenge_id, token):
    return hmac.new(settings().encryption_key.encode(), (str(challenge_id)+token).encode(), hashlib.sha256).hexdigest()

def reset_otp():
    """Eight numeric digits, including leading zeroes; never persist the plaintext."""
    return f'{secrets.randbelow(100_000_000):08d}'

def audit(conn, actor, action, detail=None):
    conn.execute("INSERT INTO audit_logs(actor,action,detail) VALUES(%s,%s,%s)", (actor,action,Jsonb(detail or {})))

def rate_limit(key, limit=10, seconds=300):
    r = Redis.from_url(settings().redis_url)
    script = "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],ARGV[1]) end; return n"
    if r.eval(script, 1, 'limit:'+digest(key), seconds) > limit:
        raise HTTPException(429, "Too many attempts. Please try again later.")

def allowed_origin(origin: str | None):
    config=settings()
    return bool(origin) and origin in {config.app_origin, *(item.strip() for item in config.additional_app_origins.split(',') if item.strip())}

def new_session(conn, user, response, code):
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions(token_hash,user_id,csrf,expires_at) VALUES(%s,%s,%s,%s)",
        (digest(token),user['id'],csrf,datetime.now(timezone.utc)+timedelta(hours=12)))
    response.set_cookie('gm_session',code+':'+token,httponly=True,secure=settings().cookie_secure,samesite='lax',max_age=43200,path='/')
    audit(conn,user['id'],'auth.login')
    return {'csrf':csrf}

def principal(request: Request):
    raw = request.cookies.get('gm_session','')
    if ':' not in raw:
        raise HTTPException(401,'Sign in required')
    code, token = raw.split(':',1)
    with scope(code) as conn:
        row = conn.execute("""SELECT u.id,u.email,u.name,r.name AS role,r.permissions,s.csrf
            FROM sessions s JOIN users u ON u.id=s.user_id JOIN roles r ON r.id=u.role_id
            WHERE s.token_hash=%s AND s.expires_at>now() AND u.active""",(digest(token),)).fetchone()
    if not row:
        raise HTTPException(401,'Session expired')
    if request.method not in ('GET','HEAD','OPTIONS'):
        if not allowed_origin(request.headers.get('origin')) or not secrets.compare_digest(request.headers.get('x-csrf-token',''),row['csrf']):
            raise HTTPException(403,'Invalid request origin or CSRF token')
    return {**row,'code':code,'token_hash':digest(token)}

def require(user,permission):
    if permission not in user['permissions']:
        raise HTTPException(403,'Permission denied')
