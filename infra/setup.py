"""Generate untracked local secrets. Never overwrite an existing environment."""
import base64, getpass, os, secrets
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'.env'
if p.exists(): raise SystemExit('.env already exists; edit it directly')
email=input('Super Admin email: ').strip()
password=getpass.getpass('Super Admin password (14+ characters): ')
if '@' not in email or len(password)<14 or any(c in password for c in "\n\r'$\\"):
    raise SystemExit('Use a valid email and a 14+ character password without quotes, dollar signs, or backslashes')
values={'POSTGRES_PASSWORD':secrets.token_urlsafe(36),'MASTER_PASSWORD':secrets.token_urlsafe(36),
 'ENCRYPTION_KEY':base64.urlsafe_b64encode(os.urandom(32)).decode(),'BOOTSTRAP_EMAIL':email,
 'BOOTSTRAP_PASSWORD':password,'APP_ORIGIN':'http://localhost:3000','COOKIE_SECURE':'false'}
fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,'w') as f: f.write('\n'.join(k+'='+v for k,v in values.items())+'\n')
print('Created .env. Configure SMTP before using email authentication.')
