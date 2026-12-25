from contextlib import contextmanager
import psycopg
from psycopg.rows import dict_row
from psycopg.conninfo import make_conninfo
from cryptography.fernet import Fernet
from .config import settings


@contextmanager
def master():
    with psycopg.connect(settings().master_url, row_factory=dict_row, connect_timeout=10) as conn:
        yield conn

def encrypt(value):
    return Fernet(settings().encryption_key.encode()).encrypt(value.encode()).decode()

def decrypt(value):
    return Fernet(settings().encryption_key.encode()).decrypt(value.encode()).decode()

def tenant_dsn(client):
    return make_conninfo(host=settings().tenant_host, port=settings().tenant_port,
        dbname=client["db_name"], user=client["db_user"], password=decrypt(client["db_password"]))

@contextmanager
def scope(code):
    if code == "platform":
        with master() as conn:
            yield conn
        return
    # Hold a shared registry lock until the tenant transaction closes. Suspension waits
    # for in-flight requests, then revokes all sessions before the status change commits.
    with master() as control:
        client = control.execute("SELECT * FROM clients WHERE code=%s AND status='active' AND licence_expires_at>now() FOR SHARE", (code,)).fetchone()
        if not client:
            from fastapi import HTTPException
            raise HTTPException(401, "Invalid credentials or unavailable workspace")
        with psycopg.connect(tenant_dsn(client), row_factory=dict_row, connect_timeout=10) as conn:
            yield conn
