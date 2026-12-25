import type {ReactNode} from 'react';
import {ChevronRight,CircleCheck,TriangleAlert,type LucideIcon} from 'lucide-react';
import type {Attention} from '@/lib/attention';
import {Tile,PageTile,type Tone} from '@/components/ui/tile';
import {PAGES} from '@/lib/pages';

export type Go={onOpen:(page:string)=>void;canOpen:(page:string)=>boolean};

export function Kpi({icon,tone,value,of,label,page,go}:{icon:LucideIcon;tone:Tone;value?:number;of?:number;label:string;page:string;go:Go}){
 const inside=<><Tile icon={icon} tone={tone} size="big"/><span><strong>{value??'–'}{of!==undefined&&value!==undefined&&<small> / {of}</small>}</strong><span>{label}</span></span></>;
 return go.canOpen(page)?<button type="button" className="card kpi" onClick={()=>go.onOpen(page)}>{inside}</button>:<div className="card kpi">{inside}</div>;
}
export function Calm({icon=CircleCheck,tone='green',title,children}:{icon?:LucideIcon;tone?:Tone;title:string;children:ReactNode}){return <div className="calm"><Tile icon={icon} tone={tone} size="big"/><b>{title}</b><span>{children}</span></div>}
export const Bones=({rows=3}:{rows?:number})=><div className="grid gap-3" role="status" aria-label="Loading">{Array.from({length:rows},(_,i)=><div key={i} className="bone h-12"/>)}</div>;

export function NeedsYou({list,loading,go}:{list:Attention[];loading:boolean;go:Go}){
 return <section className="card third" aria-label="Needs you"><div className="head"><h2>Needs you</h2>{list.length>0&&<span className="pill warn">{list.length}</span>}</div>
  {loading?<Bones/>:list.length?list.map(x=><button type="button" key={x.text} className="line" onClick={()=>go.onOpen(x.page)}><Tile icon={TriangleAlert} tone={x.level==='bad'?'rose':'amber'}/><span className="words">{x.text}<small>{x.detail}</small></span><ChevronRight size={17} className="text-muted-foreground" aria-hidden="true"/></button>)
  :<Calm title="All good">Nothing needs you right now.</Calm>}</section>;
}
export function Quick({pages,go}:{pages:string[];go:Go}){
 const list=PAGES.filter(p=>pages.includes(p.name)&&go.canOpen(p.name)).sort((a,b)=>pages.indexOf(a.name)-pages.indexOf(b.name));
 if(!list.length)return null;
 return <section className="card wide" aria-label="Quick access"><div className="head"><h2>Go straight to work</h2></div><div className="quick">{list.map(p=><button key={p.name} type="button" onClick={()=>go.onOpen(p.name)}><PageTile page={p.name}/><span><b>{p.name}</b><small>{p.hint}</small></span></button>)}</div></section>;
}
export const greeting=()=>{const hour=new Date().getHours();return hour<12?'Good morning':hour<17?'Good afternoon':'Good evening'};
