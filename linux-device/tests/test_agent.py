import tempfile
import json
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
from gm_smartbus_linux.__main__ import VERSION, connect_db, enqueue_fix, flush, save_config, main, parse_pairing_key, pair, heartbeat_loop, control_once, selected_languages, refresh_route_audio, activate_gps_match, prepare_auto_trip, finish_terminal_trip
from gm_smartbus_linux.journey import OfflineSpeaker,process_fix,should_announce,recovered_sequence,load_manifest,match_journey

class AgentTest(unittest.TestCase):
    def test_boot_arms_assigned_route_and_terminal_end_rearms(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path=Path(directory)/'device.json'
            config={'api_base':'https://example.test/api/','token':'test-token'}
            save_config(config_path,config)
            stops=[{'id':'a','sequence':1,'latitude':0,'longitude':0},
                   {'id':'b','sequence':2,'latitude':0,'longitude':.01}]
            route={'id':'11111111-1111-1111-1111-111111111111','version_id':'version-1','name':'Assigned route','up':stops,
                   'down':[{**stop,'sequence':index+1} for index,stop in enumerate(reversed(stops))]}
            manifest={'route':{'id':'11111111-1111-1111-1111-111111111111','name':'Assigned route'},'version_id':'version-1','up':stops,'down':route['down']}
            with patch('gm_smartbus_linux.__main__.api',side_effect=lambda base,path,**kwargs:[route] if path=='device/route-candidates' else manifest),\
                 patch('gm_smartbus_linux.__main__.cache_route_audio',return_value=0):
                armed=prepare_auto_trip(config_path,config)
            self.assertEqual(armed['active_trip']['direction'],'auto')
            self.assertEqual(len(json.loads(config_path.with_suffix('.candidates.json').read_text())),1)
            db=connect_db(config_path.with_suffix('.sqlite3'))
            trip_id='trip-terminal'
            db.execute('INSERT INTO device_trips(id,route_id,route_version_id,direction,started_at) VALUES(?,?,?,?,?)',
                       (trip_id,'11111111-1111-1111-1111-111111111111','version-1','up','2026-10-06T00:00:00+00:00'))
            db.commit()
            armed['active_trip']={'id':trip_id,'route_id':'11111111-1111-1111-1111-111111111111','route_version':'version-1','direction':'up'}
            save_config(config_path,armed)
            ended=finish_terminal_trip(db,config_path,armed)
            self.assertIsNone(ended['active_trip'])
            self.assertIsNotNone(db.execute('SELECT ended_at FROM device_trips WHERE id=?',(trip_id,)).fetchone()[0])
            with patch('gm_smartbus_linux.__main__.api',side_effect=OSError('offline')):
                restarted=prepare_auto_trip(config_path,ended)
            self.assertEqual(restarted['active_trip']['direction'],'auto')
            db.close()
    def test_gps_matches_route_direction_and_rejects_overlap(self):
        up=[{'id':f's{i}','sequence':i+1,'latitude':0.0,'longitude':i*.01} for i in range(4)]
        down=[{**stop,'sequence':index+1} for index,stop in enumerate(reversed(up))]
        route={'id':'r1','version_id':'v1','up':up,'down':down}
        other={'id':'r2','version_id':'v2','up':[{**stop,'latitude':.02} for stop in up],'down':[]}
        def fix(lon,at,accuracy=5):return {'latitude':0.0,'longitude':lon,'accuracy_m':accuracy,'speed_mps':8,'time':at}
        outward=match_journey(fix(.013,10),fix(.014,20),[route,other])
        self.assertEqual((outward['route_id'],outward['direction'],outward['next_stop_id']),('r1','up','s2'))
        inward=match_journey(fix(.017,10),fix(.016,20),[route,other])
        self.assertEqual((inward['direction'],inward['next_stop_id']),('down','s1'))
        self.assertIsNone(match_journey(fix(.013,10),fix(.014,20,80),[route]))
        self.assertIsNone(match_journey(fix(.013,10),fix(.014,20),[route,{**route,'id':'overlap'}]))
        first=match_journey(fix(-.0018,10),fix(-.0014,20),[route,other])
        self.assertEqual((first['direction'],first['next_stop_id']),('up','s0'))
        bent=match_journey({**fix(.0088,10),'latitude':.002},{**fix(.0095,20),'latitude':.002},[route,other])
        self.assertEqual(bent['next_stop_id'],'s1')
    def test_gps_starts_at_middle_stop_in_either_direction(self):
        up=[{'id':f's{i}','sequence':i+1,'latitude':0.0,'longitude':i*.01} for i in range(3)]
        down=[{**stop,'sequence':index+1} for index,stop in enumerate(reversed(up))]
        route={'id':'r1','version_id':'v1','up':up,'down':down}
        def fix(lon,at):return {'latitude':0.0,'longitude':lon,'accuracy_m':5,'speed_mps':8,'time':at}
        outward=match_journey(fix(.0096,10),fix(.0101,20),[route])
        self.assertEqual((outward['direction'],outward['next_stop_id'],outward['completed_sequence']),('up','s1',1))
        inward=match_journey(fix(.0104,10),fix(.0099,20),[route])
        self.assertEqual((inward['direction'],inward['next_stop_id'],inward['completed_sequence']),('down','s1',1))
    def test_terminal_passage_recovers_last_stop_only_after_outward_crossing(self):
        stops=[{'id':str(i),'sequence':i+1,'latitude':0.0,'longitude':i*.001} for i in range(4)]
        def fix(lon,at,lat=0.0,accuracy=6):
            return {'latitude':lat,'longitude':lon,'accuracy_m':accuracy,'speed_mps':7,'time':at}
        self.assertEqual(recovered_sequence(fix(.0028,10),fix(.00305,15),stops,3),4)
        self.assertEqual(recovered_sequence(fix(.0026,10),fix(.0028,15),stops,3),3)
        self.assertEqual(recovered_sequence(fix(.00305,10),fix(.0028,15),stops,3),3)
        self.assertEqual(recovered_sequence(fix(.0028,10),fix(.00305,15,lat=.002),stops,3),3)
        self.assertEqual(recovered_sequence(fix(.0028,10),fix(.00305,15,accuracy=80),stops,3),3)
    def test_verified_audio_plays_without_system_language_voice(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'stop.wav';path.write_bytes(b'RIFF'+b'\0'*60)
            speaker=OfflineSpeaker();speaker.player='/usr/bin/aplay';speaker.executable=None
            stop={'name':'Station','audio':{'gu':{'local_file':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}}}
            self.assertTrue(speaker.audio_ready(stop,['gu']))
            with patch('gm_smartbus_linux.journey.subprocess.run') as played:
                self.assertTrue(speaker.play_sync(stop,['gu']))
                played.assert_called_once_with(['/usr/bin/aplay','-q',str(path)],timeout=45,check=True)
            path.write_bytes(b'bad')
            self.assertFalse(speaker.audio_ready(stop,['gu']))
    def test_announcement_attempt_retries_from_offline_outbox(self):
        import json,time,uuid
        with tempfile.TemporaryDirectory() as directory:
            db=connect_db(Path(directory)/'device.sqlite3')
            event_id=str(uuid.uuid4());trip_id=str(uuid.uuid4());stop_id=str(uuid.uuid4())
            db.execute('''INSERT INTO announcement_events(trip_id,stop_sequence,claimed_at,event_id,stop_id,languages,eta_seconds)
                VALUES(?,?,?,?,?,?,?)''',(trip_id,2,time.time(),event_id,stop_id,json.dumps(['en','mr']),14.5));db.commit()
            config={'api_base':'https://example.test/api/','token':'secret'}
            with patch('gm_smartbus_linux.__main__.api',side_effect=OSError('offline')):
                with self.assertRaises(OSError):flush(db,config)
            self.assertEqual(db.execute('SELECT synced FROM announcement_events').fetchone()[0],0)
            calls=[]
            with patch('gm_smartbus_linux.__main__.api',side_effect=lambda base,path,payload=None,token=None,method=None:calls.append((path,payload,method)) or {'ok':True}):
                flush(db,config)
            self.assertEqual(calls[0][0],'device/announcements/'+event_id)
            self.assertEqual(calls[0][1]['languages'],['en','mr'])
            self.assertEqual(calls[0][2],'PUT')
            self.assertEqual(db.execute('SELECT synced FROM announcement_events').fetchone()[0],1)
            db.close()
    def test_remote_language_sync_and_test_ack(self):
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json'
            save_config(config,{'api_base':'https://example.test/api/','token':'secret'})
            calls=[]
            def send(base,path,payload=None,token=None):
                calls.append((path,payload))
                if path=='device/announcement-settings':return {'languages':['mr','gu']}
                if path=='device/commands':return [{'id':'command-1','kind':'announcement_test','payload':{}}]
                return {'ok':True}
            class Speaker:
                def play_sync(self,stop,languages):
                    self.languages=languages
                    return True
            speaker=Speaker()
            with patch('gm_smartbus_linux.__main__.api',side_effect=send):control_once(config,speaker)
            self.assertEqual(selected_languages(config),['mr','gu'])
            self.assertEqual(speaker.languages,['mr','gu'])
            self.assertEqual(calls[-1],('device/commands/command-1/ack',{'status':'done','result':'Playback completed'}))
    def test_active_trip_receives_new_audio_without_changing_route_version(self):
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json'
            save_config(config,{'api_base':'https://example.test/api/','token':'secret','active_trip':{'route_id':'route-1','route_version':'version-1'}})
            manifest={'route':{'id':'route-1'},'version_id':'version-1','up':[{'id':'stop-1','sequence':1,'name':'Station','audio':{'gu':{'sha256':'a'*64,'url':'/api/device/audio/test.wav'}}}],'down':[]}
            with patch('gm_smartbus_linux.__main__.api',return_value=manifest),patch('gm_smartbus_linux.__main__.cache_route_audio',return_value=1):
                self.assertTrue(refresh_route_audio(config))
            self.assertIn('gu',json.loads(config.with_suffix('.route.json').read_text())['up'][0]['audio'])
    def test_heartbeat_continues_without_gps_fix(self):
        import time
        class Stop:
            done=False
            def is_set(self):return self.done
            def wait(self,seconds):return self.done
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json';save_config(config,{'api_base':'https://example.test/api/','token':'secret'})
            last_fix=[0.0];stop=Stop();payloads=[]
            def send(base,path,payload,token):
                if path=='device/release/linux':return {'version':VERSION.replace('-linux','-pilot'),'url':'https://example.test/linux.tar.gz'}
                payloads.append(payload)
                if len(payloads)==1:last_fix[0]=time.monotonic()
                else:stop.done=True
            with patch('gm_smartbus_linux.__main__.api',side_effect=send):heartbeat_loop(config,last_fix,stop)
            self.assertEqual([item['gps_enabled'] for item in payloads],[False,True])
            self.assertEqual(payloads[0]['app_version'],VERSION)
            self.assertEqual(json.loads(config.with_suffix('.update.json').read_text())['status'],'up_to_date')
    def test_headless_agent_records_available_update(self):
        class Stop:
            done=False
            def is_set(self):return self.done
            def wait(self,seconds):return self.done
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'device.json'
            save_config(path,{'api_base':'https://example.test/api/','token':'secret'})
            stop=Stop()
            major,minor,patch_number=(int(part) for part in VERSION.split('-')[0].split('.'))
            next_version=f'{major}.{minor}.{patch_number+1}-pilot'
            def send(base,route,payload,token):
                if route=='device/release/linux':
                    stop.done=True
                    return {'version':next_version,'url':'https://example.test/linux.tar.gz','sha256':'a'*64}
                return {'ok':True}
            with patch('gm_smartbus_linux.__main__.api',side_effect=send):heartbeat_loop(path,[0.0],stop)
            update=json.loads(path.with_suffix('.update.json').read_text())
            self.assertEqual(update['status'],'update_available')
            self.assertEqual(update['available'],next_version)
    def test_headless_agent_records_rollback_offer(self):
        class Stop:
            done=False
            def is_set(self):return self.done
            def wait(self,seconds):return self.done
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'device.json';save_config(path,{'api_base':'https://example.test/api/','token':'secret'})
            stop=Stop()
            def send(base,route,payload,token):
                if route=='device/release/linux':
                    stop.done=True
                    return {'version':'0.1.1-pilot','action':'rollback','url':'https://example.test/stable.tar.gz','sha256':'a'*64}
                return {'ok':True}
            with patch('gm_smartbus_linux.__main__.api',side_effect=send):heartbeat_loop(path,[0.0],stop)
            offer=json.loads(path.with_suffix('.update.json').read_text())
            self.assertEqual(offer['status'],'rollback_available')
            self.assertEqual(offer['available'],'0.1.1-pilot')
    def test_one_paste_pairing_stores_private_token_and_rejects_active_trip(self):
        key='GM1.client-one.11111111-1111-1111-1111-111111111111.ABCDEF012345'
        self.assertEqual(parse_pairing_key(key),('client-one','11111111-1111-1111-1111-111111111111','ABCDEF012345'))
        for bad in ('GM1.client-one.bad.ABCDEF012345','GM1.client-one.11111111-1111-1111-1111-111111111111.bad','GM1..11111111-1111-1111-1111-111111111111.ABCDEF012345'):
            with self.assertRaises(ValueError):parse_pairing_key(bad)
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json'
            with patch('gm_smartbus_linux.__main__.api',return_value={'access_token':'test-token','bus_id':'bus-1'}) as call:
                self.assertEqual(pair(config,key),'bus-1')
                self.assertEqual(call.call_args.args[2]['workspace'],'client-one')
            self.assertEqual(config.stat().st_mode & 0o777,0o600)
            import json
            stored=json.loads(config.read_text());self.assertEqual(stored['token'],'test-token')
            stored['active_trip']={'id':'trip-1'};save_config(config,stored)
            with self.assertRaises(ValueError):pair(config,key)
    def test_gps_outbox_survives_reopen_and_clears_after_ack(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'gps.sqlite3'
            db=connect_db(path)
            self.assertTrue(enqueue_fix(db,{'class':'TPV','mode':3,'lat':23.0225,'lon':72.5714,'speed':8,'eph':5,'time':'2026-09-30T05:00:00Z'}))
            db.close();db=connect_db(path)
            sent=[]
            with patch('gm_smartbus_linux.__main__.api',side_effect=lambda *args:sent.append(args)):
                self.assertEqual(flush(db,{'api_base':'https://example.test/api/','token':'secret'}),1)
            self.assertEqual(sent[0][2]['events'][0]['sequence'],1)
            self.assertEqual(flush(db,{'api_base':'https://example.test/api/','token':'secret'}),0)
            db.close()

    def test_config_is_private(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'device.json';save_config(path,{'token':'secret'})
            self.assertEqual(path.stat().st_mode & 0o777,0o600)

    def test_trip_progress_and_announcement_claim_survive_restart(self):
        class Speaker:
            played=[]
            def ready(self,languages=None):return True
            def play(self,stop,languages=None):self.played.append(stop['sequence'])
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'trip.sqlite3';db=connect_db(path)
            trip={'id':'trip-1','route_version':'v1','direction':'up'}
            stops=[{'sequence':1,'name':'First','latitude':23.0,'longitude':72.0},
                   {'sequence':2,'name':'Second','name_hi':'दूसरा','name_gu':'બીજું','latitude':23.001,'longitude':72.001}]
            manifest={'version_id':'v1','up':stops};speaker=Speaker()
            def fix(lat,lon,t,accuracy=8,speed=8):return {'lat':lat,'lon':lon,'eph':accuracy,'speed':speed,'_received_at':t}
            process_fix(db,trip,manifest,fix(23.0,72.0,100),speaker)
            self.assertEqual(db.execute('SELECT current_stop FROM trip_progress').fetchone()[0],1)
            process_fix(db,trip,manifest,fix(23.0003,72.0003,105),speaker)
            self.assertEqual(speaker.played,[2])
            db.close();db=connect_db(path)
            process_fix(db,trip,manifest,fix(23.00045,72.00045,110),speaker)
            self.assertEqual(speaker.played,[2])
            process_fix(db,trip,manifest,fix(23.001,72.001,115),speaker)
            self.assertEqual(db.execute('SELECT current_stop FROM trip_progress').fetchone()[0],2)
            db.close()

    def test_announcement_gate_rejects_wrong_direction_and_bad_gps(self):
        start={'latitude':23.0,'longitude':72.0};stop={'latitude':23.001,'longitude':72.001}
        previous={'latitude':23.00005,'longitude':72.00005,'accuracy_m':8,'speed_mps':8,'time':100}
        current={'latitude':23.0003,'longitude':72.0003,'accuracy_m':8,'speed_mps':8,'time':105}
        self.assertTrue(should_announce(previous,current,start,stop))
        self.assertTrue(should_announce(previous,current,None,stop))
        self.assertFalse(should_announce(previous,{**current,'accuracy_m':80},start,stop))
        self.assertFalse(should_announce(previous,{**current,'speed_mps':0.5},start,stop))
        self.assertFalse(should_announce(current,{**previous,'time':110},start,stop))

    def test_resumed_trip_recovers_missed_stop_and_keeps_next_stop(self):
        stops=[{'sequence':i+1,'id':str(i+1),'name':name,'latitude':0.0,'longitude':i*.001} for i,name in enumerate('ABCD')]
        previous={'latitude':0.0,'longitude':.0021,'accuracy_m':6,'speed_mps':8,'time':100}
        current={**previous,'longitude':.00235,'time':105}
        self.assertEqual(recovered_sequence(previous,current,stops,2),3)
        self.assertEqual(recovered_sequence(current,{**previous,'time':110},stops,2),2)
        self.assertEqual(recovered_sequence(previous,{**current,'accuracy_m':90},stops,2),2)
        class Speaker:
            played=[]
            def ready(self,languages=None):return True
            def play(self,stop,languages=None):self.played.append(stop['name'])
        with tempfile.TemporaryDirectory() as directory:
            db=connect_db(Path(directory)/'trip.sqlite3')
            trip={'id':'resume-trip','route_version':'v1','direction':'up'}
            db.execute('INSERT INTO trip_progress(trip_id,current_stop) VALUES(?,2)',(trip['id'],))
            db.execute('INSERT INTO last_trip_fix(trip_id,latitude,longitude,accuracy_m,speed_mps,recorded_at) VALUES(?,?,?,?,?,?)',(trip['id'],0.0,.0021,6,8,100))
            speaker=Speaker()
            process_fix(db,trip,{'version_id':'v1','up':stops},{'lat':0.0,'lon':.00235,'eph':6,'speed':8,'_received_at':105},speaker)
            self.assertEqual(db.execute('SELECT current_stop FROM trip_progress').fetchone()[0],3)
            self.assertEqual(speaker.played,['D'])
            db.close();db=connect_db(Path(directory)/'trip.sqlite3')
            self.assertEqual(db.execute('SELECT current_stop FROM trip_progress').fetchone()[0],3)
            db.close()

    def test_recovery_around_bend_does_not_use_distant_parallel_road(self):
        stops=[{'sequence':1,'latitude':0.0,'longitude':-.001},
               {'sequence':2,'latitude':0.0,'longitude':0.0},
               {'sequence':3,'latitude':0.0,'longitude':.01}]
        previous={'latitude':.0011,'longitude':.0075,'accuracy_m':6,'speed_mps':8,'time':100}
        current={**previous,'latitude':.001,'longitude':.008,'time':105}
        self.assertEqual(recovered_sequence(previous,current,stops,1),2)
        self.assertEqual(recovered_sequence({**previous,'latitude':.0041},{**current,'latitude':.004},stops,1),1)

    def test_offline_trip_start_and_end_use_cached_route(self):
        import json
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json';route_id='11111111-1111-1111-1111-111111111111'
            save_config(config,{'api_base':'https://example.test/api/','token':'secret'})
            save_config(config.with_suffix('.route.json'),{'route':{'id':route_id,'name':'Test route'},'version_id':'v1',
                'up':[{'sequence':1,'name':'First','latitude':23.0,'longitude':72.0},
                      {'sequence':2,'name':'Second','latitude':23.001,'longitude':72.001}]})
            with patch.object(sys,'argv',['agent','start-trip','--config',str(config),'--route-id',route_id,'--direction','up','--offline']):main()
            self.assertEqual(json.loads(config.read_text())['active_trip']['direction'],'up')
            with patch.object(sys,'argv',['agent','end-trip','--config',str(config)]):main()
            self.assertIsNone(json.loads(config.read_text())['active_trip'])
            db=connect_db(config.with_suffix('.sqlite3'))
            row=db.execute('SELECT id,ended_at FROM device_trips').fetchone()
            self.assertTrue(row[0] and row[1])
            enqueue_fix(db,{'class':'TPV','mode':3,'lat':23.0,'lon':72.0,'time':'2026-09-30T05:00:00Z'},row[0])
            sent=[]
            with patch('gm_smartbus_linux.__main__.api',side_effect=lambda *args,**kwargs:sent.append((args,kwargs))):
                self.assertEqual(flush(db,json.loads(config.read_text())),1)
            self.assertEqual(sent[0][0][1],'device/trips/'+row[0])
            self.assertEqual(sent[0][1]['method'],'PUT')
            self.assertEqual(sent[1][0][2]['events'][0]['trip_id'],row[0])
            db.close()
            self.assertEqual([stop['name'] for stop in load_manifest(config.with_suffix('.route.json'))['down']],['Second','First'])
            with patch.object(sys,'argv',['agent','start-trip','--config',str(config),'--route-id',route_id,'--offline']):main()
            self.assertEqual(json.loads(config.read_text())['active_trip']['direction'],'down')
            with patch.object(sys,'argv',['agent','end-trip','--config',str(config)]):main()
            self.assertEqual(json.loads(config.read_text())['next_direction'],'up')

    def test_auto_trip_waits_for_gps_match_before_server_sync(self):
        with tempfile.TemporaryDirectory() as directory:
            config=Path(directory)/'device.json'
            save_config(config,{'api_base':'https://example.test/api/','token':'secret'})
            points=[{'id':str(index),'sequence':index+1,'latitude':0.0,'longitude':index*.01} for index in range(2)]
            save_config(config.with_suffix('.candidates.json'),[{'id':'11111111-1111-1111-1111-111111111111',
                'version_id':'v1','up':points,'down':list(reversed(points))}])
            with patch.object(sys,'argv',['agent','start-trip','--config',str(config),'--offline']):main()
            self.assertEqual(json.loads(config.read_text())['active_trip']['direction'],'auto')
            db=connect_db(config.with_suffix('.sqlite3'))
            self.assertEqual(db.execute('SELECT count(*) FROM device_trips').fetchone()[0],0)
            db.close()

    def test_auto_match_starts_middle_and_return_creates_fresh_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path=Path(directory)/'device.json'
            route_id='11111111-1111-1111-1111-111111111111'
            points=[{'id':str(index),'sequence':index+1,'name':f'Stop {index}',
                     'latitude':0.0,'longitude':index*.01} for index in range(3)]
            manifest={'route':{'id':route_id,'name':'Test route'},'version_id':'v1','up':points,
                      'down':[{**stop,'sequence':index+1} for index,stop in enumerate(reversed(points))]}
            pending={'id':'22222222-2222-2222-2222-222222222222','route_id':'','route_version':'',
                     'direction':'auto','auto_mode':True,'started_at':'2026-10-06T00:00:00+00:00'}
            config={'api_base':'https://example.test/api/','token':'secret','active_trip':pending}
            save_config(config_path,config);db=connect_db(config_path.with_suffix('.sqlite3'))
            up={'route_id':route_id,'version_id':'v1','direction':'up','completed_sequence':2,'next_stop_id':'2'}
            with patch('gm_smartbus_linux.__main__.api',return_value=manifest):
                config=activate_gps_match(db,config_path,config,up)
            self.assertEqual(db.execute('SELECT current_stop FROM trip_progress WHERE trip_id=?',(pending['id'],)).fetchone()[0],2)
            db.execute('UPDATE trip_progress SET current_stop=3 WHERE trip_id=?',(pending['id'],));db.commit()
            down={**up,'direction':'down','completed_sequence':1,'next_stop_id':'1'}
            config=activate_gps_match(db,config_path,config,down)
            self.assertNotEqual(config['active_trip']['id'],pending['id'])
            self.assertEqual(db.execute('SELECT direction FROM device_trips WHERE ended_at IS NULL').fetchone()[0],'down')
            self.assertIsNotNone(db.execute('SELECT ended_at FROM device_trips WHERE id=?',(pending['id'],)).fetchone()[0])
            db.close()

if __name__=='__main__': unittest.main()
