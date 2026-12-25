import uuid
import psycopg
from psycopg import sql
from .config import settings
from .db import master
from .schema import COMMON,MASTER,PERMISSIONS
from .security import hasher
from .migrations import migrate

def main():
    s=settings()
    if len(s.bootstrap_password)<14: raise ValueError('Bootstrap password must have at least 14 characters')
    with psycopg.connect(s.admin_url,autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname='gm_master'").fetchone():
            conn.execute(sql.SQL('CREATE ROLE gm_master LOGIN PASSWORD {}').format(sql.Literal(s.master_password)))
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='gm_master'").fetchone():
            conn.execute('CREATE DATABASE gm_master OWNER gm_master')
        conn.execute('REVOKE CONNECT ON DATABASE gm_master FROM PUBLIC')
    with master() as conn:
        conn.execute(COMMON); conn.execute(MASTER); migrate(conn,platform=True)
        conn.execute('INSERT INTO roles VALUES(%s,%s,%s,true) ON CONFLICT(name) DO NOTHING',
            (uuid.uuid4(),'Super Admin',PERMISSIONS+['clients.read','clients.write']))
        role=conn.execute("SELECT id FROM roles WHERE name='Super Admin'").fetchone()['id']
        conn.execute('INSERT INTO users(id,email,name,password_hash,role_id) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(email) DO NOTHING',
            (uuid.uuid4(),s.bootstrap_email.lower(),'Platform administrator',hasher.hash(s.bootstrap_password),role))
if __name__=='__main__': main()
