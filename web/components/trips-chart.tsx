'use client';
import {useState} from 'react';
import {scaleTop} from '@/lib/scale';

export type Day={day:string;up:number;down:number};
const name=(day:string,long=false)=>new Date(day+'T12:00:00').toLocaleDateString('en-GB',long?{weekday:'long',day:'numeric',month:'short'}:{weekday:'short'});

/** Trips started on each day, both directions in one column. The same numbers are there as a table. */
export function TripsChart({days}:{days:Day[]}){
 const [table,setTable]=useState(false);
 const top=scaleTop(Math.max(0,...days.map(d=>d.up+d.down))),all=days.reduce((n,d)=>n+d.up+d.down,0);
 return <><div className="head"><h2>Trips per day<small>{all} in {days.length} days</small></h2><button type="button" className="text-go" aria-pressed={table} onClick={()=>setTable(!table)}>{table?'Show chart':'Show table'}</button></div>
  {table?<div className="table-wrap"><table><thead><tr><th>Day</th><th>Up</th><th>Down</th><th>Together</th></tr></thead><tbody>{days.map(d=><tr key={d.day}><td>{name(d.day,true)}</td><td>{d.up}</td><td>{d.down}</td><td>{d.up+d.down}</td></tr>)}</tbody></table></div>
  :<><div className="legend"><span><i style={{background:'var(--s1)'}}/>Up</span><span><i style={{background:'var(--s2)'}}/>Down</span></div>
   <div className="plot"><div className="axis" aria-hidden="true"><span>{top}</span><span>{top/2}</span><span>0</span></div>
    <div className="area">{days.map(d=><div key={d.day} className="column" tabIndex={0} role="img" aria-label={`${name(d.day,true)}: ${d.up} up, ${d.down} down`}>
     <div className="stack">{d.up>0&&<i style={{height:`${d.up/top*100}%`,background:'var(--s1)'}}/>}{d.down>0&&<i style={{height:`${d.down/top*100}%`,background:'var(--s2)'}}/>}</div>
     <div className="tip" aria-hidden="true"><b>{name(d.day,true)}</b><span><i style={{background:'var(--s1)'}}/><b>{d.up}</b> up</span><span><i style={{background:'var(--s2)'}}/><b>{d.down}</b> down</span></div></div>)}</div>
    <div className="days" aria-hidden="true">{days.map(d=><span key={d.day}>{name(d.day)}</span>)}</div></div></>}</>;
}
