'use client';
import {ArrowRight,BadgeCheck,Building2,Inbox,KeyRound} from 'lucide-react';
import type {Profile} from '@/lib/api';
import type {Facts} from '@/lib/facts';
import {ago,shortDate} from '@/lib/when';
import {useLoad} from '@/lib/use-load';
import {Bones,Calm,Kpi,NeedsYou,Quick,greeting,type Go} from '@/components/overview-parts';
import {RouteMap} from '@/components/route-map';
import {Button} from '@/components/ui/button';
import {Tile} from '@/components/ui/tile';

type Application={id:string;company_name:string;contact_name:string;status:string;created_at:string};
type Company={id:string;name:string;code:string;status:string;plan:string;max_users:number;licence_expires_at:string|null};

export function PlatformOverview({profile,facts,go}:{profile:Profile;facts:Facts;go:Go}){
 const reads=profile.permissions.includes('clients.read');
 const {state}=useLoad<{asked:Application[];companies:Company[]}>({asked:reads&&'/applications?limit=25',companies:reads&&'/licence/clients'},60000);
 const dash=facts.state.dashboard?.data,licences=facts.state.licence?.data?.portfolio,problem=facts.state.dashboard?.error;
 const waiting=state.asked?.data?.filter(a=>a.status==='pending'),companies=state.companies?.data;
 const parts=licences?[{name:'Valid for more than 30 days',n:Math.max(0,(licences.valid??0)-(licences.expiring??0)),ink:'var(--ok)'},{name:'Ends within 30 days',n:licences.expiring??0,ink:'var(--warn)'},{name:'Expired',n:licences.expired??0,ink:'var(--bad)'}]:[];
 const active=dash?.insights?.active_clients??0;
 return <section className="board" aria-label="Workspace analytics">
  {problem&&<p className="error wide" role="alert">{problem}</p>}
  <div className="card hero wide"><div><h2>{greeting()}, {profile.name.split(' ')[0]}</h2><p>{dash?`${active} ${active===1?'company runs':'companies run'} on GM SmartBus, each in its own separate workspace.`:'Collecting the numbers of today…'}</p>
   <div className="acts">{go.canOpen('Applications')&&<Button onClick={()=>go.onOpen('Applications')}><Inbox/>Review applications</Button>}{go.canOpen('Clients')&&<Button variant="outline" onClick={()=>go.onOpen('Clients')}>Manage companies<ArrowRight/></Button>}</div></div><RouteMap/></div>
  <div className="kpis wide">
   <Kpi icon={Building2} tone="indigo" value={dash?.insights?.active_clients} of={dash?.counts?.clients} label="Active companies" page="Clients" go={go}/>
   <Kpi icon={Inbox} tone="amber" value={dash?.insights?.pending_applications} label="Applications waiting" page="Applications" go={go}/>
   <Kpi icon={BadgeCheck} tone="green" value={licences?.expiring} label="Licences ending in 30 days" page="Clients" go={go}/>
   <Kpi icon={KeyRound} tone="slate" value={dash?.counts?.sessions} label="Signed-in sessions" page="Sessions" go={go}/></div>
  <NeedsYou list={facts.attention} loading={!facts.state.dashboard&&facts.busy} go={go}/>
  {reads&&<section className="card two" aria-label="Applications"><div className="head"><h2>Companies asking for a workspace</h2><button type="button" className="text-go" onClick={()=>go.onOpen('Applications')}>All applications</button></div>
   {waiting?waiting.length?waiting.slice(0,5).map(a=><button type="button" className="line" key={a.id} onClick={()=>go.onOpen('Applications')}><Tile icon={Building2} tone="teal"/><span className="words">{a.company_name}<small>{a.contact_name}</small></span><small className="muted">{ago(new Date(a.created_at))}</small></button>)
   :<Calm title="Nobody is waiting">New requests from the sign-in page appear here.</Calm>:state.asked?.error?<p className="error" role="alert">{state.asked.error}</p>:<Bones/>}</section>}
  {parts.length>0&&<section className="card third" aria-label="Licences"><div className="head"><h2>Company licences</h2></div><div className="parts" aria-hidden="true">{parts.filter(p=>p.n).map(p=><i key={p.name} style={{flex:p.n,background:p.ink}}/>)}</div><ul className="parts-list">{parts.map(p=><li key={p.name}><i aria-hidden="true" style={{background:p.ink}}/>{p.name}<b>{p.n}</b></li>)}</ul></section>}
  {reads&&<section className="card two" aria-label="Next renewals"><div className="head"><h2>Next renewals</h2></div>
   {companies?companies.length?companies.slice(0,5).map(c=>{const end=c.licence_expires_at?new Date(c.licence_expires_at):null,left=end?Math.floor((end.getTime()-Date.now())/86400000):null;return <button type="button" className="line" key={c.id} onClick={()=>go.onOpen('Clients')}><Tile icon={Building2} tone="indigo"/><span className="words">{c.name}<small>{c.plan} · {c.max_users} users{end?` · until ${shortDate(end)}`:''}</small></span><span className={`pill ${left===null?'neutral':left<0?'bad':left<=30?'warn':''}`}>{left===null?'No end date':left<0?'Expired':left===0?'Ends today':`${left} ${left===1?'day':'days'} left`}</span></button>})
   :<Calm icon={Building2} tone="slate" title="No companies yet">Approve an application to create the first one.</Calm>:state.companies?.error?<p className="error" role="alert">{state.companies.error}</p>:<Bones/>}</section>}
  <Quick pages={['Clients','Applications','Email delivery','Audit logs']} go={go}/>
 </section>;
}
