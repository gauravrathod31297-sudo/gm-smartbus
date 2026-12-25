'use client';
import {useEffect,useMemo,useRef,useState,type KeyboardEvent} from 'react';
import {Dialog} from 'radix-ui';
import {LogOut,Search,SunMoon,type LucideIcon} from 'lucide-react';
import {api,type Profile} from '@/lib/api';
import {findPages,visiblePages} from '@/lib/pages';
import {PAGE_LOOK,Tile,type Tone} from '@/components/ui/tile';

type Item={id:string;group:string;title:string;detail:string;icon:LucideIcon;tone:Tone;key?:string;run:()=>void};
type Found={page:string;title:string;detail:string};

/** Ctrl+K: every page, a few actions, and the people, buses and stops the server finds. */
export function Finder({profile,onOpen,onClose,onLook,onSignOut}:{profile:Profile;onOpen:(page:string)=>void;onClose:()=>void;onLook:()=>void;onSignOut:()=>void}){
 const [text,setText]=useState(''),[found,setFound]=useState<Found[]>([]),[state,setState]=useState<'idle'|'busy'|'failed'>('idle'),[at,setAt]=useState(0);
 const list=useRef<HTMLDivElement>(null),wanted=text.trim();
 useEffect(()=>{
  setFound([]);if(wanted.length<2){setState('idle');return}
  let alive=true;setState('busy');
  const timer=setTimeout(()=>api<Found[]>('/search?q='+encodeURIComponent(wanted.slice(0,80))).then(rows=>{if(alive){setFound(rows);setState('idle')}}).catch(()=>{if(alive)setState('failed')}),200);
  return()=>{alive=false;clearTimeout(timer)};
 },[wanted]);
 const items=useMemo<Item[]>(()=>{
  const page=(name:string)=>({icon:PAGE_LOOK[name][0],tone:PAGE_LOOK[name][1],run:()=>onOpen(name)});
  const pages=(wanted?findPages(wanted,profile):visiblePages(profile)).map(p=>({id:'p-'+p.name,group:'Pages',title:p.name,detail:p.hint,key:p.key,...page(p.name)}));
  const actions=[{id:'a-look',group:'Actions',title:'Light or dark',detail:'Change the look of the console',icon:SunMoon,tone:'amber' as Tone,run:onLook},{id:'a-out',group:'Actions',title:'Sign out',detail:'End this session',icon:LogOut,tone:'rose' as Tone,run:onSignOut}]
   .filter(a=>!wanted||a.title.toLowerCase().includes(wanted.toLowerCase()));
  const open=new Set(visiblePages(profile).map(p=>p.name));
  const records=found.filter(r=>open.has(r.page)).map((r,i)=>({id:'r-'+i,group:'Records',title:r.title,detail:r.detail||r.page,...page(r.page)}));
  return [...pages,...records,...actions];
 },[wanted,found,profile,onOpen,onLook,onSignOut]);
 useEffect(()=>setAt(0),[wanted]);
 const current=Math.min(at,items.length-1);
 useEffect(()=>{list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({block:'nearest'})},[current]);
 const choose=(item?:Item)=>{if(item){onClose();item.run()}};
 const keys=(e:KeyboardEvent)=>{
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(items.length)setAt((current+(e.key==='ArrowDown'?1:-1)+items.length)%items.length)}
  if(e.key==='Enter'&&!e.nativeEvent.isComposing){e.preventDefault();choose(items[current])}
 };
 return <Dialog.Root open onOpenChange={open=>{if(!open)onClose()}}><Dialog.Portal><Dialog.Overlay className="veil"/><Dialog.Content className="finder" aria-describedby={undefined}>
  <Dialog.Title className="sr-only">Find anything</Dialog.Title>
  <div className="box"><Search aria-hidden="true"/><input role="combobox" aria-label="Find a page or record" aria-expanded="true" aria-controls="finder-list" aria-activedescendant={items[current]?.id} placeholder="Page, bus, driver, stop, person…" maxLength={80} value={text} onChange={e=>setText(e.target.value)} onKeyDown={keys}/></div>
  <div role="listbox" id="finder-list" aria-label="Results" ref={list}>{items.map((item,i)=><div key={item.id} role="presentation">
   {item.group!==items[i-1]?.group&&<h3 role="presentation">{item.group}</h3>}
   <div role="option" id={item.id} aria-selected={i===current} onMouseMove={()=>setAt(i)} onClick={()=>choose(item)}><Tile icon={item.icon} tone={item.tone} size="small"/><span className="words">{item.title}<small>{item.detail}</small></span>{item.key&&<kbd>G {item.key.toUpperCase()}</kbd>}</div></div>)}</div>
  {!items.length&&<p className="none" role="status">{state==='busy'?'Looking…':`Nothing found for “${wanted}”.`}</p>}
  {state==='failed'&&<p className="none" role="status">Records could not be searched just now. Pages still work.</p>}
  <footer aria-hidden="true"><span><kbd>↑</kbd> <kbd>↓</kbd> move</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span></footer>
 </Dialog.Content></Dialog.Portal></Dialog.Root>;
}
