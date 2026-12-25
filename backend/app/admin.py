"""Explicit operator workflow for the first Client Admin login; no platform SMTP fallback."""
import argparse, getpass
from psycopg.types.json import Jsonb
from .db import scope, encrypt
from .security import audit

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('workspace')
    args=parser.parse_args()
    if args.workspace=='platform': raise SystemExit('Platform SMTP uses deployment secrets')
    value={'host':input('Client SMTP host: ').strip(),'port':int(input('STARTTLS port [587]: ') or '587'),
      'username':input('Client SMTP username: ').strip(),'password':encrypt(getpass.getpass('Client SMTP password: ')),
      'sender':input('Client sender email: ').strip(),'tls':True}
    if not value['host'] or '@' not in value['sender']: raise SystemExit('Invalid SMTP configuration')
    with scope(args.workspace) as conn:
        conn.execute("INSERT INTO settings VALUES('smtp',%s) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(Jsonb(value),))
        audit(conn,None,'settings.smtp_bootstrapped',{'method':'operator-cli'})
    print('SMTP configured. Client Admin can use Forgot password to establish their password.')
if __name__=='__main__': main()
