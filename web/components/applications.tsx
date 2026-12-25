'use client';
import {useEffect,useState} from 'react';
import {api,type Profile} from '@/lib/api';
import {Button} from '@/components/ui/button';
type Application={id:string;code:string;company_name:string;contact_name:string;contact_email:string;contact_phone:string;notes:string;status:string;created_at:string};
export function Applications({profile}:{profile:Profile}){
 const [rows,setRows]=useState<Application[]>([]),[offset,setOffset]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 async function load(){setBusy(true);setError('');try{setRows(await api<Application[]>('/applications?limit=25&offset='+offset))}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 useEffect(()=>{void load()},[offset]);
 async function review(row:Application,action:'approve'|'reject'){
  setBusy(true);setError('');try{await api('/applications/'+row.id+'/'+action,'POST',{},profile.csrf);setNotice(action==='approve'?`${row.company_name} approved. Database provisioning is queued; an email will follow when ready.`:`${row.company_name} rejected.`);await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 return <section><div className="card p-5 mb-5"><h2>Company applications</h2><p className="muted text-xs mt-2">Review client details before creating their separate database. Approval queues provisioning.</p></div>{error&&<p className="error" role="alert">{error}</p>}{notice&&<p className="success" role="status">{notice}</p>}<div className="grid gap-4">{rows.map(row=><article className="card p-5" key={row.id}><div className="flex justify-between gap-4 flex-wrap"><div><h2>{row.company_name}</h2><p className="muted text-xs mt-1">Workspace: {row.code} · {row.status} · {new Date(row.created_at).toLocaleString()}</p></div>{row.status==='pending'&&profile.permissions.includes('clients.write')&&<div className="flex gap-2"><Button disabled={busy} onClick={()=>review(row,'approve')}>Approve and create DB</Button><Button disabled={busy} variant="outline" onClick={()=>review(row,'reject')}>Reject</Button></div>}</div><p className="text-sm mt-4">{row.contact_name} · {row.contact_email} · {row.contact_phone}</p>{row.notes&&<p className="muted text-sm mt-2 whitespace-pre-wrap">{row.notes}</p>}</article>)}{!busy&&rows.length===0&&<div className="card p-8 muted">No applications on this page.</div>}</div><div className="flex justify-between mt-4"><Button variant="outline" disabled={offset===0||busy} onClick={()=>setOffset(offset-25)}>Previous</Button><Button variant="outline" disabled={rows.length<25||busy} onClick={()=>setOffset(offset+25)}>Next</Button></div></section>;
}
