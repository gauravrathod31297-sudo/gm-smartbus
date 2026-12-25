'use client';
import {useState} from 'react';
import {MonitorCheck,MonitorSmartphone} from 'lucide-react';
import {api,type Profile} from '@/lib/api';
import {useLoad} from '@/lib/use-load';
import {ago,clock,dayWord} from '@/lib/when';
import {Bones} from '@/components/overview-parts';
import {Button} from '@/components/ui/button';
import {Tile} from '@/components/ui/tile';

type Session={created_at:string;expires_at:string;current:boolean};

export function Sessions({profile}:{profile:Profile}){
 const {state,reload}=useLoad<{list:Session[]}>({list:'/sessions'}),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const list=[...(state.list?.data??[])].sort((a,b)=>Number(b.current)-Number(a.current)||Date.parse(b.created_at)-Date.parse(a.created_at)),others=list.filter(s=>!s.current).length;
 async function end(){setBusy(true);setError('');setNotice('');try{await api('/sessions/revoke-others','POST',{},profile.csrf);setNotice('Other sessions revoked.');await reload()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <section>{(error||state.list?.error)&&<p className="error" role="alert">{error||state.list?.error}</p>}{notice&&<p className="success" role="status">{notice}</p>}
  <div className="card p-5"><div className="head"><h2>Where you are signed in</h2><Button variant="outline" disabled={busy||!others} onClick={end}>Sign out other sessions</Button></div>
   {!state.list?<Bones/>:list.map(s=>{const from=new Date(s.created_at),to=new Date(s.expires_at);return <div className="line" key={s.created_at}><Tile icon={s.current?MonitorCheck:MonitorSmartphone} tone={s.current?'green':'slate'}/><span className="words">{s.current?'This browser':'Another browser or app'}<small>Signed in {ago(from)} · ends {dayWord(to).toLowerCase()} at {clock(to)}</small></span>{s.current&&<span className="pill">You are here</span>}</div>})}</div>
  <p className="muted text-sm mt-4">See one you do not know? Sign out the others, then change your password with “Forgot the password?” on the sign-in page.</p></section>;
}
