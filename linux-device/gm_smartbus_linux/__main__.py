import argparse
import getpass
import json
import hashlib
import os
import socket
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from .journey import LANGUAGES,OfflineSpeaker,load_manifest,complete_return_manifest,process_fix,match_journey,distance_m

VERSION='0.1.21-linux'
DEFAULT_API_BASE='https://smartbus.example.com/api/'

def parse_pairing_key(value):
    parts=value.strip().split('.')
    if len(parts)!=4 or parts[0]!='GM1' or not parts[1].islower() or len(parts[3])!=12:
        raise ValueError('Invalid pairing key. Issue a new key from the client Devices page.')
    try: device_id=str(uuid.UUID(parts[2]))
    except ValueError as exc: raise ValueError('Invalid device ID in pairing key.') from exc
    if not parts[1][0].isalpha() or not all(c.islower() or c.isdigit() or c=='-' for c in parts[1]) or len(parts[1])>40 or not all(c in '0123456789ABCDEF' for c in parts[3]):
        raise ValueError('Invalid pairing key. Issue a new key from the client Devices page.')
    return parts[1],device_id,parts[3]

def pair(config_path,key,api_base=DEFAULT_API_BASE):
    workspace,device_id,code=parse_pairing_key(key)
    if config_path.exists():
        try: current=json.loads(config_path.read_text())
        except (OSError,ValueError): current={}
        if current.get('active_trip'): raise ValueError('End the active trip before pairing again.')
    result=api(api_base,'device/activate',{'workspace':workspace,'device_id':device_id,'activation_code':code,'platform':'linux'})
    save_config(config_path,{'api_base':api_base,'workspace':workspace,'device_id':device_id,'token':result['access_token']})
    return result['bus_id']

def api(base,path,payload=None,token=None,method=None):
    if not base.startswith('https://') and not base.startswith('http://127.0.0.1:'):
        raise ValueError('Use HTTPS for a deployed bus device')
    body=json.dumps(payload).encode() if payload is not None else None
    headers={'Content-Type':'application/json','User-Agent':'GM-SmartBus-Linux/'+VERSION}
    if token: headers['Authorization']='Bearer '+token
    with urlopen(Request(base.rstrip('/')+'/'+path.lstrip('/'),data=body,headers=headers,method=method or ('POST' if body else 'GET')),timeout=15) as response:
        return json.load(response)

def cache_route_audio(manifest,config,config_path):
    """Fetch authenticated audio before departure; keep checksum-verified files offline."""
    origin=urlsplit(config['api_base'])
    root=f'{origin.scheme}://{origin.netloc}'
    directory=config_path.parent/'audio'
    count=0
    for direction in ('up','down'):
        for stop in manifest.get(direction,[]):
            for asset in stop.get('audio',{}).values():
                path=asset.get('url','')
                digest=asset.get('sha256','')
                if not path.startswith('/api/device/audio/') or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
                    continue
                target=directory/(digest+'.wav')
                if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                    temporary=None
                    try:
                        with urlopen(Request(root+path,headers={'Authorization':'Bearer '+config['token']}),timeout=30) as reply:
                            data=reply.read(5_000_001)
                        if len(data)>5_000_000 or hashlib.sha256(data).hexdigest()!=digest:
                            continue
                        directory.mkdir(parents=True,exist_ok=True)
                        temporary=directory/(digest+'.'+uuid.uuid4().hex+'.tmp')
                        temporary.write_bytes(data)
                        os.replace(temporary,target)
                    except (OSError,ValueError):continue
                    finally:
                        if temporary:temporary.unlink(missing_ok=True)
                asset['local_file']=str(target)
                count+=1
    return count

def save_config(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    fd=os.open(temporary,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    try:
        with os.fdopen(fd,'w') as file:
            json.dump(data,file);file.flush();os.fsync(file.fileno())
        os.replace(temporary,path)
    finally:
        if temporary.exists():temporary.unlink()
    os.chmod(path,0o600)

def connect_db(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path)
    db.execute('''CREATE TABLE IF NOT EXISTS gps_events (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,recorded_at TEXT NOT NULL,
        latitude REAL NOT NULL,longitude REAL NOT NULL,accuracy_m REAL NOT NULL,speed_mps REAL NOT NULL,trip_id TEXT)''')
    if 'trip_id' not in {row[1] for row in db.execute('PRAGMA table_info(gps_events)')}:
        db.execute('ALTER TABLE gps_events ADD COLUMN trip_id TEXT')
    db.execute('''CREATE TABLE IF NOT EXISTS device_trips (
        id TEXT PRIMARY KEY,route_id TEXT NOT NULL,route_version_id TEXT NOT NULL,direction TEXT NOT NULL,
        started_at TEXT NOT NULL,ended_at TEXT,synced_ended_at TEXT)''')
    db.execute('CREATE TABLE IF NOT EXISTS trip_progress (trip_id TEXT PRIMARY KEY,current_stop INTEGER NOT NULL DEFAULT 0)')
    db.execute('CREATE TABLE IF NOT EXISTS announcement_events (trip_id TEXT NOT NULL,stop_sequence INTEGER NOT NULL,claimed_at REAL NOT NULL,PRIMARY KEY(trip_id,stop_sequence))')
    columns={row[1] for row in db.execute('PRAGMA table_info(announcement_events)')}
    for name,definition in [('event_id','TEXT'),('stop_id','TEXT'),('languages','TEXT'),('eta_seconds','REAL'),('synced','INTEGER NOT NULL DEFAULT 0')]:
        if name not in columns:db.execute(f'ALTER TABLE announcement_events ADD COLUMN {name} {definition}')
    db.execute('CREATE TABLE IF NOT EXISTS last_trip_fix (trip_id TEXT PRIMARY KEY,latitude REAL NOT NULL,longitude REAL NOT NULL,accuracy_m REAL NOT NULL,speed_mps REAL NOT NULL,recorded_at REAL NOT NULL)')
    db.commit()
    return db

def enqueue_fix(db,fix,trip_id=None):
    if fix.get('class')!='TPV' or fix.get('mode',0)<2 or not all(k in fix for k in ('lat','lon')): return False
    lat,lon=float(fix['lat']),float(fix['lon'])
    if not (-90<=lat<=90 and -180<=lon<=180): return False
    accuracy=max(0,min(500,float(fix.get('eph') or 50)))
    speed=max(0,min(100,float(fix.get('speed') or 0)))
    recorded=fix.get('time') or datetime.now(timezone.utc).isoformat()
    db.execute('INSERT INTO gps_events(id,recorded_at,latitude,longitude,accuracy_m,speed_mps,trip_id) VALUES(?,?,?,?,?,?,?)',
               (str(uuid.uuid4()),recorded,lat,lon,accuracy,speed,trip_id))
    db.commit()
    return True

def flush(db,config):
    rows=db.execute('SELECT id,route_id,route_version_id,direction,started_at,ended_at,synced_ended_at FROM device_trips WHERE synced_ended_at IS NULL OR synced_ended_at<>COALESCE(ended_at,\'\') ORDER BY started_at').fetchall()
    for id,route_id,version,direction,started,ended,_ in rows:
        api(config['api_base'],'device/trips/'+id,{'id':id,'route_id':route_id,'route_version_id':version,
            'direction':direction,'started_at':started,'ended_at':ended},config['token'],method='PUT')
        db.execute('UPDATE device_trips SET synced_ended_at=? WHERE id=?',(ended or '',id));db.commit()
    attempts=db.execute('''SELECT event_id,trip_id,stop_id,languages,eta_seconds,claimed_at FROM announcement_events
        WHERE synced=0 AND event_id IS NOT NULL AND stop_id IS NOT NULL ORDER BY claimed_at LIMIT 100''').fetchall()
    for event_id,trip_id,stop_id,languages,eta,claimed_at in attempts:
        api(config['api_base'],'device/announcements/'+event_id,{'trip_id':trip_id,'stop_id':stop_id,
            'status':'queued','languages':json.loads(languages),'eta_seconds':eta,
            'occurred_at':datetime.fromtimestamp(claimed_at,timezone.utc).isoformat()},config['token'],method='PUT')
        db.execute('UPDATE announcement_events SET synced=1 WHERE event_id=?',(event_id,));db.commit()
    rows=db.execute('SELECT sequence,id,recorded_at,latitude,longitude,accuracy_m,speed_mps,trip_id FROM gps_events ORDER BY sequence LIMIT 100').fetchall()
    if not rows: return 0
    fields=('sequence','id','recorded_at','latitude','longitude','accuracy_m','speed_mps','trip_id')
    api(config['api_base'],'device/locations',{'events':[dict(zip(fields,row)) for row in rows]},config['token'])
    db.executemany('DELETE FROM gps_events WHERE sequence=?',[(row[0],) for row in rows]);db.commit()
    return len(rows)

def gps_stream(host='127.0.0.1',port=2947):
    with socket.create_connection((host,port),timeout=15) as connection:
        connection.settimeout(45)
        connection.sendall(b'?WATCH={"enable":true,"json":true}\n')
        with connection.makefile('r') as stream:
            for line in stream:
                try: yield json.loads(line)
                except json.JSONDecodeError: continue

def heartbeat_loop(config_path,last_fix,stop=None):
    stop=stop or threading.Event()
    last_update_check=-1800
    while not stop.is_set():
        try:
            config=json.loads(config_path.read_text())
            api(config['api_base'],'device/heartbeat',{'battery_percent':None,
                'gps_enabled':bool(last_fix[0]) and time.monotonic()-last_fix[0]<90,
                'app_version':VERSION},config['token'])
            if time.monotonic()-last_update_check>=1800:
                release=api(config['api_base'],'device/release/linux',None,config['token'])
                version=str(release.get('version') or '')
                current=tuple(int(part) for part in VERSION.split('-')[0].split('.'))
                offered=tuple(int(part) for part in version.split('-')[0].split('.')) if version else ()
                rollback=release.get('action')=='rollback'
                installable=len(offered)==3 and (offered!=current if rollback else offered>current)
                if installable and str(release.get('url','')).startswith('https://'):
                    status='rollback_available' if rollback else 'update_available'
                    save_config(config_path.with_suffix('.update.json'),{'status':status,'installed':VERSION,'available':version,'url':release['url'],'sha256':release.get('sha256','')})
                    print('Linux rollback available:' if rollback else 'Linux update available:',version,'— install from Deployment:',release['url'],flush=True)
                else:
                    save_config(config_path.with_suffix('.update.json'),{'status':'up_to_date','installed':VERSION})
                last_update_check=time.monotonic()
        except (OSError,ValueError,KeyError,TimeoutError) as exc:
            print('Heartbeat unavailable; retrying:',type(exc).__name__,flush=True)
        stop.wait(30)

def selected_languages(config_path):
    saved=load_manifest(config_path.with_suffix('.announcement.json')).get('languages')
    return saved if isinstance(saved,list) and saved and len(saved)==len(set(saved)) and all(x in LANGUAGES for x in saved) else list(LANGUAGES)

def announcement_sample(config_path):
    manifest=load_manifest(config_path.with_suffix('.route.json'))
    for direction in ('up','down'):
        for stop in manifest.get(direction,[]):
            if stop.get('audio'):return stop
    return {'name':'GM SmartBus test stop','name_hi':'जी एम स्मार्टबस परीक्षण स्टॉप',
            'name_mr':'जी एम स्मार्टबस चाचणी थांबा','name_gu':'જી એમ સ્માર્ટબસ પરીક્ષણ સ્ટોપ'}

def control_once(config_path,speaker):
    config=json.loads(config_path.read_text())
    settings=api(config['api_base'],'device/announcement-settings',token=config['token'])
    languages=settings.get('languages')
    if isinstance(languages,list) and languages and len(languages)==len(set(languages)) and all(x in LANGUAGES for x in languages):
        save_config(config_path.with_suffix('.announcement.json'),{'languages':languages})
    receipts_path=config_path.with_suffix('.commands.json')
    receipts=load_manifest(receipts_path)
    for command in api(config['api_base'],'device/commands',token=config['token']):
        if command.get('kind')!='announcement_test':continue
        command_id=str(command['id'])
        if command_id in receipts:
            result=receipts[command_id]
        else:
            ok=speaker.play_sync(announcement_sample(config_path),selected_languages(config_path))
            result={'status':'done' if ok else 'failed','result':'Playback completed' if ok else 'Speech engine or audio output unavailable'}
            receipts={**dict(list(receipts.items())[-19:]),command_id:result}
            save_config(receipts_path,receipts)
        api(config['api_base'],'device/commands/'+str(command['id'])+'/ack',
            result,config['token'])

def control_loop(config_path,speaker,stop=None):
    stop=stop or threading.Event()
    ticks=0
    while not stop.is_set():
        try:control_once(config_path,speaker)
        except (OSError,ValueError,KeyError,TimeoutError) as exc:
            print('Announcement settings unavailable; using cached languages:',type(exc).__name__,flush=True)
        if ticks%4==0:
            try:refresh_route_candidates(config_path)
            except (OSError,ValueError,KeyError,TimeoutError) as exc:
                print('Route candidates unavailable; using cached waypoints:',type(exc).__name__,flush=True)
            try:refresh_route_audio(config_path)
            except (OSError,ValueError,KeyError,TimeoutError) as exc:
                print('Route audio refresh unavailable; using cached audio:',type(exc).__name__,flush=True)
        ticks+=1
        stop.wait(15)

def refresh_route_audio(config_path):
    config=json.loads(config_path.read_text())
    trip=config.get('active_trip')
    if not trip or not trip.get('route_id'):return False
    manifest=complete_return_manifest(api(config['api_base'],'device/routes/'+trip['route_id'],token=config['token']))
    if manifest.get('version_id')!=trip['route_version']:return False
    cache_route_audio(manifest,config,config_path)
    save_config(config_path.with_suffix('.route.json'),manifest)
    return True

def cached_route_path(config_path,route_id):
    return config_path.parent/(config_path.stem+'.route-'+str(uuid.UUID(route_id))+'.json')

def refresh_route_candidates(config_path):
    """Replace stale route candidates with the server's current bus-authorized set."""
    config=json.loads(config_path.read_text())
    candidates=api(config['api_base'],'device/route-candidates',token=config['token'])
    save_config(config_path.with_suffix('.candidates.json'),candidates)
    for route in candidates[:12]:
        cached=cached_route_path(config_path,route['id'])
        if cached.exists():
            try:
                if str(json.loads(cached.read_text()).get('version_id'))==str(route['version_id']):continue
            except (OSError,ValueError):pass
        try:
            manifest=complete_return_manifest(api(config['api_base'],'device/routes/'+route['id'],token=config['token']))
            cache_route_audio(manifest,config,config_path)
            save_config(cached,manifest)
        except (OSError,ValueError,KeyError):
            print('Route audio could not be prefetched:',route.get('name','route'),flush=True)
    return candidates

def activate_gps_match(db,config_path,config,match):
    """Resolve a GPS route locally; a return leg gets a new trip for repeat announcements."""
    cached=cached_route_path(config_path,match['route_id'])
    manifest=load_manifest(cached)
    if str(manifest.get('version_id'))!=match['version_id']:
        manifest=complete_return_manifest(api(config['api_base'],'device/routes/'+match['route_id'],token=config['token']))
        if str(manifest['version_id'])!=match['version_id']:
            raise ValueError('Route changed while detecting GPS direction')
        cache_route_audio(manifest,config,config_path)
        save_config(cached,manifest)
    save_config(config_path.with_suffix('.route.json'),manifest)
    old=config['active_trip']
    if old['direction']=='auto':
        trip={**old,'route_id':match['route_id'],'route_version':match['version_id'],'direction':match['direction']}
    else:
        ended=datetime.now(timezone.utc).isoformat()
        db.execute('UPDATE device_trips SET ended_at=? WHERE id=?',(ended,old['id']))
        trip={'id':str(uuid.uuid4()),'route_id':match['route_id'],'route_version':match['version_id'],
              'direction':match['direction'],'auto_mode':True,'started_at':ended}
    db.execute('INSERT INTO trip_progress(trip_id,current_stop) VALUES(?,?)',
               (trip['id'],match['completed_sequence']))
    db.execute('INSERT INTO device_trips(id,route_id,route_version_id,direction,started_at) VALUES(?,?,?,?,?)',
               (trip['id'],trip['route_id'],trip['route_version'],trip['direction'],trip['started_at']))
    db.commit()
    config['active_trip']=trip;save_config(config_path,config)
    print('GPS matched',manifest['route']['name'],trip['direction'],'next stop',match['next_stop_id'],flush=True)
    return config

def prepare_auto_trip(config_path,config,online=True):
    """Arm route detection on boot without asking the driver to start a trip."""
    if config.get('active_trip'):
        return config
    candidates_path=config_path.with_suffix('.candidates.json')
    candidates=[]
    synced=False
    if online:
        try:
            candidates=refresh_route_candidates(config_path)
            synced=True
        except (OSError,ValueError,KeyError,TimeoutError):
            print('Route sync unavailable; using cached route candidates.',flush=True)
    if not synced and candidates_path.exists():
        candidates=json.loads(candidates_path.read_text())
    if not any(len(route.get(direction) or [])>=2 for route in candidates for direction in ('up','down')):
        return config
    config['active_trip']={'id':str(uuid.uuid4()),'route_id':'','route_version':'','direction':'auto',
                           'auto_mode':True,'started_at':datetime.now(timezone.utc).isoformat()}
    save_config(config_path,config)
    print('Automatic GPS route detection armed.',flush=True)
    return config

def finish_terminal_trip(db,config_path,config):
    trip=config.get('active_trip')
    if not trip or trip.get('direction')=='auto':return config
    ended=datetime.now(timezone.utc).isoformat()
    db.execute('UPDATE device_trips SET ended_at=? WHERE id=? AND ended_at IS NULL',(ended,trip['id']))
    db.commit()
    config['active_trip']=None
    save_config(config_path,config)
    print('Terminal dwell completed; trip ended automatically.',flush=True)
    return config

def run(config_path):
    config=json.loads(config_path.read_text())
    db=connect_db(config_path.with_suffix('.sqlite3'))
    if not config.get('active_trip'):
        config=prepare_auto_trip(config_path,config)
    speaker=OfflineSpeaker()
    last_fix=[0.0]
    previous_match_fix=None
    terminal_since=None
    next_route_sync=0.0
    threading.Thread(target=heartbeat_loop,args=(config_path,last_fix),daemon=True,name='smartbus-heartbeat').start()
    threading.Thread(target=control_loop,args=(config_path,speaker),daemon=True,name='smartbus-announcements').start()
    while True:
        try:
            for fix in gps_stream(config.get('gpsd_host','127.0.0.1'),int(config.get('gpsd_port',2947))):
                config=json.loads(config_path.read_text())
                if not config.get('active_trip') and time.monotonic()>=next_route_sync:
                    config=prepare_auto_trip(config_path,config)
                    next_route_sync=time.monotonic()+60
                trip=config.get('active_trip')
                linked_trip=trip.get('id') if trip and trip.get('direction')!='auto' else None
                if enqueue_fix(db,fix,linked_trip):
                    last_fix[0]=time.monotonic()
                    current_match_fix={'latitude':float(fix['lat']),'longitude':float(fix['lon']),
                        'accuracy_m':float(fix.get('eph') or 50),'speed_mps':float(fix.get('speed') or 0),
                        'time':time.time()}
                    matched_now=False
                    if trip and (trip.get('direction')=='auto' or trip.get('auto_mode')):
                        candidates_path=config_path.with_suffix('.candidates.json')
                        candidates=json.loads(candidates_path.read_text()) if candidates_path.exists() else []
                        match=match_journey(previous_match_fix,current_match_fix,candidates)
                        if match:
                            current_stops=(load_manifest(config_path.with_suffix('.route.json')).get(trip['direction']) or []) if trip.get('direction')!='auto' else []
                            progress=db.execute('SELECT current_stop FROM trip_progress WHERE trip_id=?',(trip['id'],)).fetchone() if current_stops else None
                            finished=bool(progress and progress[0]>=len(current_stops))
                            opposite=match['direction']!=trip.get('direction')
                            away_from_terminal=bool(current_stops and distance_m(current_match_fix['latitude'],current_match_fix['longitude'],current_stops[-1]['latitude'],current_stops[-1]['longitude'])>120)
                            restart_same=not opposite and match['completed_sequence']<len(current_stops) and away_from_terminal
                            if trip.get('direction')=='auto' or (match['route_id']==trip['route_id'] and finished and (opposite or restart_same)):
                                config=activate_gps_match(db,config_path,config,match)
                                matched_now=True
                    previous_match_fix=current_match_fix
                    manifest=load_manifest(config_path.with_suffix('.route.json'))
                    manifest['announcement_languages']=selected_languages(config_path)
                    process_fix(db,config.get('active_trip'),manifest,{**fix,'_received_at':current_match_fix['time']},speaker,matched_now)
                    active=config.get('active_trip')
                    if active and active.get('direction') in ('up','down'):
                        progress=db.execute('SELECT current_stop FROM trip_progress WHERE trip_id=?',(active['id'],)).fetchone()
                        stops=manifest.get(active['direction']) or []
                        at_terminal=bool(progress and len(stops)>=2 and progress[0]>=len(stops) and
                                         current_match_fix['accuracy_m']<=40 and current_match_fix['speed_mps']<1.5)
                        terminal_since=(terminal_since or time.monotonic()) if at_terminal else None
                        if terminal_since and time.monotonic()-terminal_since>=180:
                            config=finish_terminal_trip(db,config_path,config)
                            terminal_since=None
                    else:terminal_since=None
                flush(db,config)
        except (OSError,ValueError,KeyError,TimeoutError) as exc:
            print('Connection unavailable; retrying buffered GPS data:',type(exc).__name__,flush=True)
            time.sleep(10)
            try: flush(db,config)
            except (OSError,ValueError,KeyError,TimeoutError): pass

def main():
    parser=argparse.ArgumentParser(description='GM SmartBus Linux bus device')
    sub=parser.add_subparsers(dest='command',required=True)
    activation=sub.add_parser('activate');activation.add_argument('--api-base',required=True);activation.add_argument('--workspace',required=True);activation.add_argument('--device-id',required=True);activation.add_argument('--config',type=Path,required=True)
    pairing=sub.add_parser('pair');pairing.add_argument('--config',type=Path,required=True);pairing.add_argument('--api-base',default=DEFAULT_API_BASE)
    service=sub.add_parser('run');service.add_argument('--config',type=Path,required=True)
    routes=sub.add_parser('routes');routes.add_argument('--config',type=Path,required=True)
    start=sub.add_parser('start-trip');start.add_argument('--config',type=Path,required=True);start.add_argument('--route-id');start.add_argument('--direction',choices=['auto','up','down'],default='auto');start.add_argument('--offline',action='store_true')
    end=sub.add_parser('end-trip');end.add_argument('--config',type=Path,required=True)
    status=sub.add_parser('status');status.add_argument('--config',type=Path,required=True)
    language_command=sub.add_parser('languages');language_command.add_argument('--config',type=Path,required=True);language_command.add_argument('--select',nargs='+',choices=list(LANGUAGES))
    test_command=sub.add_parser('test-announcement');test_command.add_argument('--config',type=Path,required=True)
    args=parser.parse_args()
    if args.command=='activate':
        code=getpass.getpass('One-time device activation code: ')
        result=api(args.api_base,'device/activate',{'workspace':args.workspace,'device_id':args.device_id,'activation_code':code,'platform':'linux'})
        save_config(args.config,{'api_base':args.api_base,'workspace':args.workspace,'device_id':args.device_id,'token':result['access_token']})
        print('Device activated for bus',result['bus_id'])
    elif args.command=='pair':
        key=getpass.getpass('Paste the one-time pairing key from Devices: ')
        try: bus_id=pair(args.config,key,args.api_base)
        except ValueError as exc: raise SystemExit(str(exc)) from exc
        print('Paired successfully with bus',bus_id)
    elif args.command=='run':run(args.config)
    elif args.command=='routes':
        config=json.loads(args.config.read_text())
        for route in api(config['api_base'],'device/routes',token=config['token']):print(route['id'],route['code'],route['name'])
    elif args.command=='start-trip':
        config=json.loads(args.config.read_text())
        if config.get('active_trip'):raise SystemExit('End the current trip first')
        if not args.route_id:
            if args.direction!='auto':raise SystemExit('A manual direction requires --route-id')
            candidates_path=args.config.with_suffix('.candidates.json')
            if args.offline:
                if not candidates_path.exists():raise SystemExit('Sync route candidates online before offline route detection')
                candidates=json.loads(candidates_path.read_text())
            else:
                candidates=api(config['api_base'],'device/route-candidates',token=config['token'])
                save_config(candidates_path,candidates)
                for route in candidates[:12]:
                    try:
                        manifest=complete_return_manifest(api(config['api_base'],'device/routes/'+route['id'],token=config['token']))
                        cache_route_audio(manifest,config,args.config)
                        save_config(cached_route_path(args.config,route['id']),manifest)
                    except (OSError,ValueError,KeyError):
                        print('Route audio could not be prefetched:',route.get('name','route'),flush=True)
            if not any(len(route.get(direction) or [])>=2 for route in candidates for direction in ('up','down')):
                raise SystemExit('Add at least two stops to an active route first')
            trip={'id':str(uuid.uuid4()),'route_id':'','route_version':'','direction':'auto',
                  'auto_mode':True,'started_at':datetime.now(timezone.utc).isoformat()}
            config['active_trip']=trip;save_config(args.config,config)
            print('GPS route detection started. Drive along the route; announcements wait for a confident match.')
        else:
            direction=config.get('next_direction','up') if args.direction=='auto' else args.direction
            route_id=str(uuid.UUID(args.route_id))
            cache=args.config.with_suffix('.route.json')
            if args.offline:
                manifest=load_manifest(cache)
                if manifest.get('route',{}).get('id')!=route_id:raise SystemExit('Requested route is not cached')
            else:
                manifest=complete_return_manifest(api(config['api_base'],'device/routes/'+route_id,token=config['token']))
                cache_route_audio(manifest,config,args.config)
                save_config(cache,manifest)
            if len(manifest.get(direction) or [])<2:raise SystemExit('Route needs at least two stops in that direction')
            trip={'id':str(uuid.uuid4()),'route_id':route_id,'route_version':manifest['version_id'],'direction':direction,'started_at':datetime.now(timezone.utc).isoformat()}
            with closing(connect_db(args.config.with_suffix('.sqlite3'))) as db, db:
                db.execute('INSERT INTO trip_progress(trip_id,current_stop) VALUES(?,0)',(trip['id'],))
                db.execute('INSERT INTO device_trips(id,route_id,route_version_id,direction,started_at) VALUES(?,?,?,?,?)',
                    (trip['id'],route_id,manifest['version_id'],direction,trip['started_at']))
            config['active_trip']=trip;save_config(args.config,config)
            print('Trip started:',manifest['route']['name'],direction,trip['id'])
    elif args.command=='end-trip':
        config=json.loads(args.config.read_text())
        if not config.get('active_trip'):raise SystemExit('No active trip')
        print('Trip ended:',config['active_trip']['id'])
        with closing(connect_db(args.config.with_suffix('.sqlite3'))) as db, db:
            db.execute('UPDATE device_trips SET ended_at=? WHERE id=?',(datetime.now(timezone.utc).isoformat(),config['active_trip']['id']))
        config['next_direction']='down' if config['active_trip']['direction']=='up' else 'up'
        config['active_trip']=None;save_config(args.config,config)
    elif args.command=='status':
        config=json.loads(args.config.read_text());trip=config.get('active_trip')
        if not trip:print('No active trip')
        else:
            with closing(connect_db(args.config.with_suffix('.sqlite3'))) as db, db:
                row=db.execute('SELECT current_stop FROM trip_progress WHERE trip_id=?',(trip['id'],)).fetchone()
            print('Active trip',trip['id'],'direction',trip['direction'],'last reached stop',row[0] if row else 0)
        update=load_manifest(args.config.with_suffix('.update.json'))
        if update.get('status')=='update_available':print('Update available:',update.get('available'),'—',update.get('url'))
        elif update.get('status')=='rollback_available':print('Rollback available:',update.get('available'),'— install from Deployment:',update.get('url'))
        elif update.get('status')=='up_to_date':print('App up to date:',update.get('installed'))
    elif args.command=='languages':
        if args.select:
            save_config(args.config.with_suffix('.announcement.json'),{'languages':list(dict.fromkeys(args.select))})
            print('Languages saved locally. Dashboard selection will sync when the device is online.')
        print('Announcement languages:',', '.join(selected_languages(args.config)))
    elif args.command=='test-announcement':
        ok=OfflineSpeaker().play_sync(announcement_sample(args.config),selected_languages(args.config))
        if not ok:raise SystemExit('Audio test failed: check espeak-ng and the speaker output.')
        print('Announcement test completed.')

if __name__=='__main__': main()
