'use client';
import {ArrowRight,BusFront,CalendarClock,CircleCheck,Circle,IdCard,KeyRound,MapPinned,Router,ShieldCheck,Users} from 'lucide-react';
import type {Profile} from '@/lib/api';
import type {Facts} from '@/lib/facts';
import {clock,dayWord} from '@/lib/when';
import {useLoad} from '@/lib/use-load';
import {Bones,Calm,Kpi,NeedsYou,Quick,greeting,type Go} from '@/components/overview-parts';
import {RouteMap} from '@/components/route-map';
import {TripsChart,type Day} from '@/components/trips-chart';
import {Button} from '@/components/ui/button';
import {Tile} from '@/components/ui/tile';

type Departure={id:string;scheduled_at:string;route_name:string;bus_registration:string|null;direction:'up'|'down';label:string};
const are=(n:number,one:string,more:string)=>`${n} ${n===1?one:more}`;

export function ClientOverview({profile,facts,go}:{profile:Profile;facts:Facts;go:Go}){
 const can=(p:string)=>profile.permissions.includes(p),fleet=can('fleet.read');
 const {state}=useLoad<{next:Departure[];days:Day[]}>({next:can('routes.read')&&'/services/upcoming',days:can('reports.read')&&'/reports/trips/daily?days=7'},60000);
 const dash=facts.state.dashboard?.data,buses=facts.state.buses?.data,res=facts.state.resources?.data,problem=facts.state.dashboard?.error||facts.state.buses?.error;
 const active=buses?.active??0,ready=buses?.ready??0,share=active?Math.round(ready/active*100):0,days=state.days?.data,next=state.next?.data?.slice(0,5);
 const steps=buses&&res&&dash?[
  {done:(dash.insights?.stops??0)>1&&(dash.insights?.routes??0)>0,text:'A route with its stops',page:'Routes & stops'},{done:buses.total>0,text:'Your first bus',page:'Buses'},
  {done:(res.drivers?.total??0)>0,text:'A driver',page:'Drivers'},{done:(res.devices?.active??0)>0,text:'A bus computer, paired',page:'Devices'},{done:ready>0,text:'Everything linked to the bus',page:'Buses'}]:[];
 const starting=steps.length>0&&steps.some(s=>!s.done)&&ready===0;
 const line=!buses?'':buses.trips_running?`${are(buses.trips_running,'bus is','buses are')} on a trip now. ${ready} of ${active} active buses are ready for service.`:`No trip is running now. ${ready} of ${active} active buses are ready for service.`;
 return <section className="board" aria-label="Workspace analytics">
  {problem&&<p className="error wide" role="alert">{problem}</p>}
  <div className="card hero wide"><div><h2>{greeting()}, {profile.name.split(' ')[0]}</h2><p>{fleet?line||'Collecting the numbers of today…':'Your team and your access in this workspace.'}</p>
   <div className="acts">{go.canOpen('Live tracking')&&<Button onClick={()=>go.onOpen('Live tracking')}><MapPinned/>Open the live map</Button>}{go.canOpen('Complete setup')&&<Button variant="outline" onClick={()=>go.onOpen('Complete setup')}>Set up a bus<ArrowRight/></Button>}</div></div><RouteMap/></div>
  {fleet?<div className="kpis wide">
   <Kpi icon={MapPinned} tone="green" value={buses?.trips_running} label="Trips running" page="Live tracking" go={go}/>
   <Kpi icon={Router} tone="indigo" value={res?.devices?.online} of={res?.devices?.assigned} label="Bus computers online" page="Devices" go={go}/>
   <Kpi icon={BusFront} tone="blue" value={buses?.ready} of={buses?.active} label="Buses ready" page="Buses" go={go}/>
   <Kpi icon={IdCard} tone="cyan" value={res?.drivers?.assigned} of={res?.drivers?.available} label="Drivers with a bus" page="Drivers" go={go}/>
  </div>:<div className="kpis wide">
   <Kpi icon={Users} tone="pink" value={dash?.counts?.users} label="Team members" page="Users" go={go}/><Kpi icon={ShieldCheck} tone="violet" value={dash?.counts?.roles} label="Roles" page="Roles" go={go}/><Kpi icon={KeyRound} tone="slate" value={dash?.counts?.sessions} label="Signed-in sessions" page="Sessions" go={go}/></div>}
  {starting&&<section className="card wide" aria-label="First steps"><div className="head"><h2>Your first bus, step by step<small>{steps.filter(s=>s.done).length} of {steps.length} done</small></h2>{go.canOpen('Complete setup')&&<button type="button" className="text-go" onClick={()=>go.onOpen('Complete setup')}>Do it all in one go</button>}</div>
   <div className="quick">{steps.map(s=><button key={s.text} type="button" disabled={!go.canOpen(s.page)} onClick={()=>go.onOpen(s.page)}><Tile icon={s.done?CircleCheck:Circle} tone={s.done?'green':'slate'}/><span><b>{s.text}</b><small>{s.done?'Done':'Still to do'}</small></span></button>)}</div></section>}
  {fleet&&<NeedsYou list={facts.attention} loading={!facts.state.buses&&facts.busy} go={go}/>}
  {can('reports.read')&&<section className="card two" aria-label="Trips per day">{days?days.some(d=>d.up+d.down)?<TripsChart days={days}/>:<><div className="head"><h2>Trips per day</h2></div><Calm icon={MapPinned} tone="slate" title="No trips in the last 7 days">They appear here when a bus computer starts one.</Calm></>:state.days?.error?<p className="error" role="alert">{state.days.error}</p>:<Bones rows={4}/>}</section>}
  {fleet&&<section className="card third" aria-label="Ready for service"><div className="head"><h2>Ready for service</h2></div>{buses?<><div className="dial" role="img" aria-label={`${ready} of ${active} active buses are ready`}><svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="52"/>{ready>0&&<circle className="value" cx="60" cy="60" r="52" strokeDasharray="326.7" strokeDashoffset={326.7*(1-ready/Math.max(active,1))}/>}</svg><strong>{active?`${share}%`:'–'}<small>{ready} of {active}</small></strong></div>
   <p className="muted text-center text-sm">{!active?'No active bus yet.':buses.needs_setup?'The others miss a route, a driver or a computer.':'Every active bus has a route, a driver and a computer.'}</p></>:<Bones/>}</section>}
  {can('routes.read')&&<section className="card two" aria-label="Next departures"><div className="head"><h2>Next departures</h2>{go.canOpen('Routes & stops')&&<button type="button" className="text-go" onClick={()=>go.onOpen('Routes & stops')}>Timetable</button>}</div>
   {next?next.length?next.map(d=>{const at=new Date(d.scheduled_at);return <div className="line" key={d.id+d.scheduled_at}><Tile icon={CalendarClock} tone="teal"/><span className="words">{d.route_name}<small>{[d.label,d.direction==='up'?'Up':'Down',d.bus_registration||'No bus yet'].filter(Boolean).join(' · ')}</small></span><span className="text-right"><b className="tabular-nums">{clock(at)}</b><small className="muted block">{dayWord(at)}</small></span></div>})
   :<Calm icon={CalendarClock} tone="slate" title="No departures planned">Add times to a route and they appear here.</Calm>:state.next?.error?<p className="error" role="alert">{state.next.error}</p>:<Bones rows={4}/>}</section>}
  <Quick pages={['Buses','Routes & stops','Drivers','Reports']} go={go}/>
 </section>;
}
