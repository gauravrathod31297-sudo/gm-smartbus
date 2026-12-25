'use client';
import {useEffect,useState,type FormEvent} from 'react';
import {api,type Profile} from '@/lib/api';
import {Button} from '@/components/ui/button';

type Event={id:string;kind:'offline'|'recovered';occurred_at:string;device_name:string;bus_registration:string|null};
type Company={code:string;name:string;status:string};
type Preferences={email_notifications:boolean;trip_alerts:boolean;device_alerts:boolean};

export function Notifications({profile,workspace,onWorkspace}:{profile:Profile;workspace:string;onWorkspace:(code:string)=>void}){
 const code=profile.code==='platform'?workspace:profile.code;
 const canRead=profile.permissions.includes('notifications.read')&&profile.permissions.includes('fleet.read');
 const [companies,setCompanies]=useState<Company[]>([]),[draft,setDraft]=useState(code),[events,setEvents]=useState<Event[]>([]),[page,setPage]=useState(0),[prefs,setPrefs]=useState<Preferences>({email_notifications:false,trip_alerts:false,device_alerts:false}),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{setDraft(code);setPage(0)},[code]);
 useEffect(()=>{void api<Preferences>('/notifications/preferences').then(setPrefs).catch(e=>setError((e as Error).message));if(profile.code==='platform')void api<Company[]>('/clients?limit=100').then(setCompanies).catch(()=>{})},[profile.code]);
 async function refresh(){if(!code||!canRead)return;setBusy(true);setError('');try{setEvents(await api<Event[]>('/notifications/events?workspace='+encodeURIComponent(code)+'&limit=25&offset='+page*25))}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 useEffect(()=>{void refresh()},[code,page,canRead]);
 async function save(e:FormEvent){e.preventDefault();setBusy(true);setError('');setNotice('');try{await api('/notifications/preferences','PUT',prefs,profile.csrf);setNotice('Preferences saved. Device connection events remain in this company’s history.')}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <section className="space-y-5" aria-label="Operational notifications">
  {profile.code==='platform'&&<form className="card p-5 flex flex-wrap gap-3 items-end" onSubmit={e=>{e.preventDefault();onWorkspace(draft.trim().toLowerCase())}}><label className="flex-1 min-w-48">Client company<select value={draft} onChange={e=>setDraft(e.target.value)} required><option value="">Select company</option>{companies.filter(c=>c.status==='active').map(c=><option key={c.code} value={c.code}>{c.name}</option>)}</select></label><Button>Open company</Button></form>}
  {error&&<p className="error" role="alert">{error}</p>}{notice&&<p className="success" role="status">{notice}</p>}
  <div className="card p-6"><div className="flex justify-between gap-3"><div><h2>Device connection events</h2><p className="muted text-sm mt-2">During an active trip, an event is recorded after the device stops checking in for two minutes. Recovery is recorded when it reconnects.</p></div><Button variant="outline" disabled={busy||!code} onClick={refresh}>Refresh</Button></div>{!canRead?<p className="muted mt-5">Your role cannot view device events.</p>:!code?<p className="muted mt-5">Select a company to view its events.</p>:<><div className="table-wrap mt-5"><table><thead><tr><th>TIME</th><th>DEVICE</th><th>BUS</th><th>EVENT</th></tr></thead><tbody>{events.map(event=><tr key={event.id}><td>{new Date(event.occurred_at).toLocaleString()}</td><td>{event.device_name}</td><td>{event.bus_registration||'—'}</td><td><span className={'pill '+(event.kind==='recovered'?'':'neutral')}>{event.kind==='offline'?'Connection lost':'Connected again'}</span></td></tr>)}</tbody></table>{!busy&&events.length===0&&<p className="muted p-5">No device connection events recorded.</p>}</div><div className="flex gap-2 items-center justify-end mt-4"><Button variant="outline" disabled={busy||page===0} onClick={()=>setPage(page-1)}>Previous</Button><span className="text-sm">Page {page+1}</span><Button variant="outline" disabled={busy||events.length<25} onClick={()=>setPage(page+1)}>Next</Button></div></>}</div>
  <form className="card p-6 grid gap-4" onSubmit={save}><h2>Your notification preferences</h2><p className="muted text-sm">Enable email alerts and choose trip or device events. Trip alerts cover start and end; device alerts cover connection loss and recovery. Company SMTP must be configured. Security emails remain separate.</p>{([['email_notifications','Email alerts'],['trip_alerts','Trip start and end alerts'],['device_alerts','Device connection alerts']] as const).map(([key,label])=><label key={key} className="flex gap-3 items-center"><input className="w-auto" type="checkbox" checked={prefs[key]} onChange={e=>setPrefs(old=>({...old,[key]:e.target.checked}))}/>{label}</label>)}<Button className="w-fit" disabled={busy}>Save preferences</Button></form>
 </section>;
}
