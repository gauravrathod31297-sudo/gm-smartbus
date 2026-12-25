"""Offline route progress and duplicate-safe approach announcements for the bus computer."""
import json
import hashlib
import math
import shutil
import subprocess
import threading
import uuid
from pathlib import Path

LANGUAGES={
    'en':('Next stop: {name}. Please prepare to alight.','name'),
    'hi':('अगला स्टॉप: {name}। कृपया उतरने के लिए तैयार रहें।','name_hi'),
    'mr':('पुढील थांबा: {name}. कृपया उतरण्यासाठी तयार राहा.','name_mr'),
    'gu':('આગળનું સ્ટોપ: {name}. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.','name_gu'),
}

def distance_m(a,b,c,d):
    lat=math.radians(c-a);lon=math.radians(d-b)
    h=math.sin(lat/2)**2+math.cos(math.radians(a))*math.cos(math.radians(c))*math.sin(lon/2)**2
    return 2*6371000*math.asin(math.sqrt(h))

def match_journey(previous,current,routes):
    """Find a single route/direction/next stop from two precise moving fixes."""
    if not previous or previous['accuracy_m']>60 or current['accuracy_m']>40:return None
    elapsed=current['time']-previous['time']
    if not 2<=elapsed<=45:return None
    lon_metres=111320*math.cos(math.radians(current['latitude']))
    dx=(current['longitude']-previous['longitude'])*lon_metres
    dy=(current['latitude']-previous['latitude'])*111320
    movement=math.hypot(dx,dy)
    if movement<max(12,current['accuracy_m']*.8):return None
    matches=[]
    for route in routes:
        for direction in ('up','down'):
            stops=route.get(direction) or []
            if len(stops)>=2:
                first,second=stops[:2]
                ax=(second['longitude']-first['longitude'])*lon_metres
                ay=(second['latitude']-first['latitude'])*111320
                length=math.hypot(ax,ay)
                heading=(dx*ax+dy*ay)/(movement*length) if length>=50 else 0
                distance=distance_m(current['latitude'],current['longitude'],first['latitude'],first['longitude'])
                closing=distance_m(previous['latitude'],previous['longitude'],first['latitude'],first['longitude'])-distance
                if distance<=200 and closing>=max(5,current['accuracy_m']*.2) and heading>=.55:
                    matches.append({'route_id':str(route['id']),'version_id':str(route['version_id']),
                        'direction':direction,'completed_sequence':0,'next_stop_id':str(first['id']),
                        'score':distance+(1-heading)*100+30})
            for start,end in zip(stops,stops[1:]):
                ax=(end['longitude']-start['longitude'])*lon_metres
                ay=(end['latitude']-start['latitude'])*111320
                length=math.hypot(ax,ay)
                if length<50:continue
                heading=(dx*ax+dy*ay)/(movement*length)
                end_distance=distance_m(current['latitude'],current['longitude'],end['latitude'],end['longitude'])
                closing=distance_m(previous['latitude'],previous['longitude'],end['latitude'],end['longitude'])-end_distance
                near_stop=end_distance<=250 and closing>=max(5,current['accuracy_m']*.2) and heading>=.45
                if heading<.72 and not near_stop:continue
                px=(current['longitude']-start['longitude'])*lon_metres
                py=(current['latitude']-start['latitude'])*111320
                progress=(px*ax+py*ay)/(length*length)
                if not -.08<=progress<=1.08 and not near_stop:continue
                cross=abs(px*ay-py*ax)/length
                if cross>min(180,max(60,length*.12)) and not near_stop:continue
                score=cross+(1-heading)*100+max(0,-progress,progress-1)*length
                matches.append({'route_id':str(route['id']),'version_id':str(route['version_id']),
                    'direction':direction,'completed_sequence':start['sequence'],
                    'next_stop_id':str(end['id']),'score':score})
                if start['sequence']>1 and distance_m(current['latitude'],current['longitude'],start['latitude'],start['longitude'])<=70 and heading>=.6 and progress<=.08:
                    matches.append({'route_id':str(route['id']),'version_id':str(route['version_id']),
                        'direction':direction,'completed_sequence':start['sequence']-1,
                        'next_stop_id':str(start['id']),'score':score-1})
    matches.sort(key=lambda item:item['score'])
    if not matches:return None
    best=matches[0]
    rival=next((item for item in matches if item['route_id']!=best['route_id'] or item['direction']!=best['direction']),None)
    if rival and rival['score']<best['score']+max(35,current['accuracy_m']*1.5):return None
    return best

def should_announce(previous,current,start,stop,lead_seconds=15):
    if not previous or current['accuracy_m']>40 or previous['accuracy_m']>60:return False
    elapsed=current['time']-previous['time']
    if not 2<=elapsed<=45 or current['speed_mps']>40 or previous['speed_mps']>40:return False
    distance=distance_m(current['latitude'],current['longitude'],stop['latitude'],stop['longitude'])
    old=distance_m(previous['latitude'],previous['longitude'],stop['latitude'],stop['longitude'])
    closing=old-distance
    if closing<max(3,current['accuracy_m']*.15):return False
    closing_speed=closing/elapsed
    reported=current['speed_mps']
    if 0<reported<1.2 or closing_speed<1.2:return False
    speed=closing_speed*.7+(reported if reported>=1.2 else closing_speed)*.3
    if distance>min(650,max(55,speed*(lead_seconds+4))) or distance<max(12,current['accuracy_m']*.5) or distance/speed>lead_seconds:return False
    if not start:return True
    lon_metres=111320*math.cos(math.radians(current['latitude']))
    ax=(stop['longitude']-start['longitude'])*lon_metres;ay=(stop['latitude']-start['latitude'])*111320
    length2=ax*ax+ay*ay
    if length2<25:return True
    dx=(current['longitude']-previous['longitude'])*lon_metres;dy=(current['latitude']-previous['latitude'])*111320
    travel=math.hypot(dx,dy)
    return travel>=3 and (dx*ax+dy*ay)/(travel*math.sqrt(length2))>-.15

def recovered_sequence(previous,current,stops,current_sequence):
    """Advance past missed stops only on accurate forward motion along the route."""
    if not previous or current['accuracy_m']>35 or previous['accuracy_m']>60:return current_sequence
    elapsed=current['time']-previous['time']
    if not 2<=elapsed<=45:return current_sequence
    lon_metres=111320*math.cos(math.radians(current['latitude']))
    mx=(current['longitude']-previous['longitude'])*lon_metres
    my=(current['latitude']-previous['latitude'])*111320
    movement=math.hypot(mx,my)
    if movement<8:return current_sequence
    recovered=current_sequence
    for start,end in zip(stops,stops[1:]):
        if start['sequence']<=current_sequence:continue
        ax=(end['longitude']-start['longitude'])*lon_metres
        ay=(end['latitude']-start['latitude'])*111320
        length2=ax*ax+ay*ay
        if length2<2500:continue
        px=(current['longitude']-start['longitude'])*lon_metres
        py=(current['latitude']-start['latitude'])*111320
        progress=(px*ax+py*ay)/length2
        cross=abs(px*ay-py*ax)/math.sqrt(length2)
        heading=(mx*ax+my*ay)/(movement*math.sqrt(length2))
        on_corridor=.15<=progress<=1.15 and cross<=max(45,current['accuracy_m']*2) and heading>=.5
        from_distance=distance_m(current['latitude'],current['longitude'],start['latitude'],start['longitude'])
        to_distance=distance_m(current['latitude'],current['longitude'],end['latitude'],end['longitude'])
        old_from=distance_m(previous['latitude'],previous['longitude'],start['latitude'],start['longitude'])
        old_to=distance_m(previous['latitude'],previous['longitude'],end['latitude'],end['longitude'])
        around_bend=(cross<=min(300,max(120,math.sqrt(length2)*.25)) and
                     to_distance<=min(1500,math.sqrt(length2)*.6) and
                     from_distance>to_distance+max(30,current['accuracy_m']*2) and
                     from_distance-old_from>=3 and old_to-to_distance>=3)
        if on_corridor or around_bend:
            recovered=max(recovered,start['sequence'])
    # A precise fix just beyond the final stop can establish terminal passage
    # even when no fix fell inside the usual 40 m arrival circle. Do not infer
    # passage from proximity alone: the bus must cross the terminal plane while
    # moving outward in the final route corridor.
    if len(stops)>=2 and recovered==stops[-1]['sequence']-1:
        start,end=stops[-2:]
        ax=(end['longitude']-start['longitude'])*lon_metres
        ay=(end['latitude']-start['latitude'])*111320
        length2=ax*ax+ay*ay
        if length2>=2500:
            px=(current['longitude']-start['longitude'])*lon_metres
            py=(current['latitude']-start['latitude'])*111320
            old_px=(previous['longitude']-start['longitude'])*lon_metres
            old_py=(previous['latitude']-start['latitude'])*111320
            progress=(px*ax+py*ay)/length2
            old_progress=(old_px*ax+old_py*ay)/length2
            cross=abs(px*ay-py*ax)/math.sqrt(length2)
            heading=(mx*ax+my*ay)/(movement*math.sqrt(length2))
            if (old_progress<1<=progress<=1.15 and cross<=max(35,current['accuracy_m']*1.5)
                    and heading>=.7 and distance_m(current['latitude'],current['longitude'],end['latitude'],end['longitude'])<=150):
                recovered=end['sequence']
    return recovered

class OfflineSpeaker:
    def __init__(self): self.executable=shutil.which('espeak-ng');self.player=shutil.which('aplay');self._ready={}
    def audio_files(self,stop,languages):
        if not self.player or not languages:return None
        files=[]
        for language in languages:
            asset=stop.get('audio',{}).get(language,{})
            local=asset.get('local_file')
            if not local or not Path(local).is_file() or hashlib.sha256(Path(local).read_bytes()).hexdigest()!=asset.get('sha256'):
                return None
            files.append(local)
        return files
    def audio_ready(self,stop,languages):return self.audio_files(stop,languages) is not None
    def ready(self,languages=None):
        languages=languages or list(LANGUAGES)
        key=tuple(languages)
        if key not in self._ready:
            self._ready[key]=bool(self.executable)
            if self._ready[key]:
                try:
                    for language in languages:
                        result=subprocess.run([self.executable,f'--voices={language}'],capture_output=True,text=True,timeout=5,check=True)
                        if len(result.stdout.splitlines())<2:self._ready[key]=False;break
                except (OSError,subprocess.SubprocessError):self._ready[key]=False
        return self._ready[key]
    def play(self,stop,languages=None):
        languages=languages or list(LANGUAGES)
        threading.Thread(target=self.play_sync,args=(stop,languages),daemon=True).start()

    def play_sync(self,stop,languages):
        if not languages or any(language not in LANGUAGES for language in languages):
            return False
        files=self.audio_files(stop,languages)
        if files is not None:
            for local in files:
                try:subprocess.run([self.player,'-q',local],timeout=45,check=True)
                except (OSError,subprocess.SubprocessError):return False
            return True
        if not self.ready(languages):return False
        for language in languages:
            template,field=LANGUAGES[language]
            name=stop.get(field) or stop['name']
            try:subprocess.run([self.executable,'-v',language,template.format(name=name)],timeout=30,check=True)
            except (OSError,subprocess.SubprocessError):return False
        return True

def process_fix(db,trip,manifest,fix,speaker,just_matched=False):
    """Persist one fix and announcement claim before scheduling any audio playback."""
    if not trip or manifest.get('version_id')!=trip.get('route_version'):return
    stops=sorted(manifest.get(trip['direction'],[]),key=lambda stop:stop['sequence'])
    if not stops:return
    trip_id=trip['id']
    db.execute('INSERT OR IGNORE INTO trip_progress(trip_id,current_stop) VALUES(?,0)',(trip_id,))
    current_stop=db.execute('SELECT current_stop FROM trip_progress WHERE trip_id=?',(trip_id,)).fetchone()[0]
    old=db.execute('SELECT latitude,longitude,accuracy_m,speed_mps,recorded_at FROM last_trip_fix WHERE trip_id=?',(trip_id,)).fetchone()
    previous=dict(zip(('latitude','longitude','accuracy_m','speed_mps','time'),old)) if old else None
    current={'latitude':float(fix['lat']),'longitude':float(fix['lon']),'accuracy_m':max(0,min(500,float(fix.get('eph') or 50))),
             'speed_mps':max(0,min(100,float(fix.get('speed') or 0))),'time':float(fix.get('_received_at') or 0)}
    progress=recovered_sequence(previous,current,stops,current_stop)
    if progress>current_stop:
        db.execute('UPDATE trip_progress SET current_stop=? WHERE trip_id=?',(progress,trip_id))
        current_stop=progress
    next_stop=next((stop for stop in stops if stop['sequence']>current_stop),None)
    prior_stop=next((stop for stop in reversed(stops) if stop['sequence']<=current_stop),None)
    languages=manifest.get('announcement_languages') or list(LANGUAGES)
    audio=next_stop.get('audio',{}) if next_stop else {}
    duration=sum(float(audio[language].get('duration_seconds',0)) for language in languages if language in audio)
    lead_seconds=min(45,max(15,duration+2)) if len(audio)>=len(languages) else 15
    start_at_stop=(just_matched and next_stop and current['accuracy_m']<=35 and current['speed_mps']>=1.2 and
                   distance_m(current['latitude'],current['longitude'],next_stop['latitude'],next_stop['longitude'])<=70)
    if next_stop and (start_at_stop or should_announce(previous,current,prior_stop,next_stop,lead_seconds)) and (getattr(speaker,'audio_ready',lambda *args:False)(next_stop,languages) or speaker.ready(languages)):
        distance=distance_m(current['latitude'],current['longitude'],next_stop['latitude'],next_stop['longitude'])
        eta=min(120,max(0,distance/max(1.2,current['speed_mps'])))
        claim=db.execute('''INSERT OR IGNORE INTO announcement_events
            (trip_id,stop_sequence,claimed_at,event_id,stop_id,languages,eta_seconds)
            VALUES(?,?,?,?,?,?,?)''',(trip_id,next_stop['sequence'],current['time'],
            str(uuid.uuid4()) if next_stop.get('id') else None,next_stop.get('id'),json.dumps(languages),eta))
        db.commit()
        if claim.rowcount:speaker.play(next_stop,languages)
    if next_stop and current['accuracy_m']<=35 and distance_m(current['latitude'],current['longitude'],next_stop['latitude'],next_stop['longitude'])<=40:
        db.execute('UPDATE trip_progress SET current_stop=? WHERE trip_id=?',(next_stop['sequence'],trip_id))
    db.execute('''INSERT INTO last_trip_fix(trip_id,latitude,longitude,accuracy_m,speed_mps,recorded_at)
        VALUES(?,?,?,?,?,?) ON CONFLICT(trip_id) DO UPDATE SET latitude=excluded.latitude,longitude=excluded.longitude,
        accuracy_m=excluded.accuracy_m,speed_mps=excluded.speed_mps,recorded_at=excluded.recorded_at''',
        (trip_id,current['latitude'],current['longitude'],current['accuracy_m'],current['speed_mps'],current['time']))
    db.commit()

def load_manifest(path:Path):
    return complete_return_manifest(json.loads(path.read_text())) if path.exists() else {}

def complete_return_manifest(manifest):
    """Use the outward stop snapshot in reverse if no return plan was supplied."""
    if not manifest.get('down') and len(manifest.get('up') or [])>=2:
        manifest={**manifest,'down':[
            {**stop,'direction':'down','sequence':sequence,'generated':True}
            for sequence,stop in enumerate(reversed(manifest['up']),1)]}
    return manifest
