"""Authenticated, company-scoped live location stream."""
import json
import asyncio
import time
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from redis.asyncio import Redis
from starlette.concurrency import run_in_threadpool
from .config import settings
from .db import scope
from .fleet import latest_locations
from .security import allowed_origin, digest

router=APIRouter()

async def send_bounded(ws:WebSocket,payload):
    await asyncio.wait_for(ws.send_json(payload),timeout=3)

def socket_actor(cookie:str):
    if ':' not in cookie: raise HTTPException(401,'Sign in required')
    code,token=cookie.split(':',1)
    with scope(code) as conn:
        user=conn.execute('''SELECT u.id,r.permissions FROM sessions s JOIN users u ON u.id=s.user_id
            JOIN roles r ON r.id=u.role_id WHERE s.token_hash=%s AND s.expires_at>now() AND u.active''',
            (digest(token),)).fetchone()
    if not user: raise HTTPException(401,'Session expired')
    return {**user,'code':code}

def scoped_snapshot(cookie:str,workspace:str|None):
    user=socket_actor(cookie)
    if not {'tracking.read','fleet.read'}.issubset(user['permissions']): raise HTTPException(403,'Tracking access denied')
    if user['code']=='platform':
        if 'clients.read' not in user['permissions'] or not workspace or workspace=='platform':
            raise HTTPException(403,'Select an accessible company')
    elif workspace and workspace!=user['code']: raise HTTPException(403,'Company workspace mismatch')
    company=workspace if user['code']=='platform' else user['code']
    return company,jsonable_encoder(latest_locations(workspace=company,user=user))

@router.websocket('/ws/tracking')
async def tracking_socket(ws:WebSocket,workspace:str|None=None):
    if not allowed_origin(ws.headers.get('origin')):
        await ws.close(code=1008);return
    cookie=ws.cookies.get('gm_session','')
    try: company,rows=await run_in_threadpool(scoped_snapshot,cookie,workspace)
    except HTTPException:
        await ws.close(code=1008);return
    redis=Redis.from_url(settings().redis_url,decode_responses=True)
    last_check=time.monotonic()
    receiver=None
    try:
        async with redis.pubsub() as pubsub:
            await pubsub.subscribe('tracking:'+company)
            await ws.accept()
            await send_bounded(ws,{'type':'snapshot','locations':rows})
            receiver=asyncio.create_task(ws.receive())
            while True:
                incoming=asyncio.create_task(pubsub.get_message(ignore_subscribe_messages=True,timeout=5))
                done,_=await asyncio.wait({receiver,incoming},return_when=asyncio.FIRST_COMPLETED)
                if receiver in done:
                    event=receiver.result()
                    if event['type']=='websocket.disconnect':
                        incoming.cancel();break
                    receiver=asyncio.create_task(ws.receive())
                message=incoming.result() if incoming in done else None
                if incoming not in done: incoming.cancel()
                if time.monotonic()-last_check>=20:
                    try:
                        refreshed,_=await run_in_threadpool(scoped_snapshot,cookie,workspace)
                        if refreshed!=company: raise HTTPException(403,'Company changed')
                    except HTTPException:
                        await ws.close(code=1008);return
                    await send_bounded(ws,{'type':'heartbeat'})
                    last_check=time.monotonic()
                if message and message['type']=='message':
                    payload=json.loads(message['data'])
                    if payload.get('type')=='location': await send_bounded(ws,payload)
    except (OSError,RuntimeError,WebSocketDisconnect,asyncio.TimeoutError):
        pass
    finally:
        if receiver: receiver.cancel()
        await redis.aclose()
