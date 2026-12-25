'use client';
import {useCallback,useEffect,useRef,useState,type ReactNode} from 'react';
import {DropdownMenu} from 'radix-ui';
import {Bell,BusFront,ChartColumn,CircleCheck,Cog,Grid2x2,KeyRound,LayoutDashboard,LogOut,Moon,Route,Search,ShieldCheck,Sun,TriangleAlert,Users,type LucideIcon} from 'lucide-react';
import type {Profile} from '@/lib/api';
import type {Attention} from '@/lib/attention';
import {groupsFor,visiblePages} from '@/lib/pages';
import {useLook} from '@/lib/look';
import {Finder} from '@/components/finder';
import {SideDrawer} from '@/components/ui/side-drawer';
import {PAGE_LOOK,PageTile,Tile} from '@/components/ui/tile';

const ICONS:Record<string,LucideIcon>={Overview:LayoutDashboard,Fleet:BusFront,Routes:Route,People:Users,Insights:ChartColumn,Platform:ShieldCheck,Settings:Cog};
type Props={profile:Profile;name:string;color:string;page:string;support:string|null;attention:Attention[];onOpen:(page:string)=>void;onSignOut:()=>void;children:ReactNode};

/** The frame around every page: sections in the rail (a dock on phones), their pages as tabs, and one way to find anything. */
export function Shell({profile,name,color,page,support,attention,onOpen,onSignOut,children}:Props){
 const [look,changeLook]=useLook(),[finding,setFinding]=useState(false),[more,setMore]=useState(false);
 const groups=groupsFor(profile),group=groups.find(g=>g.pages.some(p=>p.name===page))!,hint=group.pages.find(p=>p.name===page)!.hint;
 const dock=(profile.code==='platform'?['Overview','Platform','Fleet','People']:['Overview','Fleet','Routes','Insights']).filter(n=>groups.some(g=>g.name===n));
 const tabs=useRef<HTMLElement>(null),closeFinder=useCallback(()=>setFinding(false),[]);
 useEffect(()=>{tabs.current?.querySelector('[aria-current]')?.scrollIntoView({block:'nearest',inline:'center'})},[page]);
 useEffect(()=>{ // Ctrl+K or / finds; G and then a letter opens a page
  let waiting=0;
  const press=(e:KeyboardEvent)=>{
   if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();setMore(false);setFinding(true);return}
   const target=e.target as HTMLElement;
   if(e.ctrlKey||e.metaKey||e.altKey||target.closest?.('input,textarea,select,[contenteditable],[role=dialog],[role=menu]'))return;
   if(e.key==='/'){e.preventDefault();setFinding(true)}
   else if(e.key==='g')waiting=Date.now();
   else if(Date.now()-waiting<1500){waiting=0;const wanted=visiblePages(profile).find(p=>p.key===e.key.toLowerCase());if(wanted)onOpen(wanted.name)}
  };
  window.addEventListener('keydown',press);return()=>window.removeEventListener('keydown',press);
 },[profile,onOpen]);
 const urgent=attention.some(x=>x.level==='bad');
 return <div className="app" style={{['--brand' as string]:color}}>
  <nav className="rail" aria-label="Sections">
   <span className="tile brand-tile" aria-hidden="true"><BusFront/></span>
   {groups.map(g=>{const Icon=ICONS[g.name];return <button key={g.name} type="button" className={dock.includes(g.name)?'':'rail-only'} aria-current={g===group?'true':undefined} onClick={()=>onOpen(g.pages[0].name)}><Icon aria-hidden="true"/>{g.name}</button>})}
   <span className="gap"/>
   <button type="button" className="dock-only" aria-current={dock.includes(group.name)?undefined:'true'} aria-haspopup="dialog" onClick={()=>setMore(true)}><Grid2x2 aria-hidden="true"/>More</button>
  </nav>
  <div className="main">
   <header className="top">
    <div className="title"><h1>{page}</h1><p>{page==='Overview'?name+(profile.code==='platform'?' · Platform':''):hint}</p></div>
    <button type="button" className="seek" aria-label="Find anything" aria-keyshortcuts="Control+K" onClick={()=>setFinding(true)}><Search size={18} aria-hidden="true"/><span>Find anything</span><kbd>Ctrl K</kbd></button>
    <DropdownMenu.Root><DropdownMenu.Trigger asChild><button type="button" className="round relative" aria-label={attention.length?`${attention.length} to look at`:'Nothing to look at'}><Bell/>{attention.length>0&&<span className={`bell-count ${urgent?'bad':''}`} aria-hidden="true">{attention.length}</span>}</button></DropdownMenu.Trigger>
     <DropdownMenu.Portal><DropdownMenu.Content className="menu w-[min(360px,92vw)]" align="end" sideOffset={8}>{attention.length?attention.map(x=><DropdownMenu.Item key={x.text} onSelect={()=>onOpen(x.page)}><Tile icon={TriangleAlert} tone={x.level==='bad'?'rose':'amber'} size="small"/><span className="min-w-0"><b className="block font-semibold">{x.text}</b><small className="muted">{x.detail}</small></span></DropdownMenu.Item>)
      :<div className="calm"><Tile icon={CircleCheck} tone="green"/><b>All good</b>Nothing needs you right now.</div>}</DropdownMenu.Content></DropdownMenu.Portal></DropdownMenu.Root>
    <button type="button" className="round" aria-label="Light or dark" onClick={changeLook}>{look==='light'?<Moon/>:<Sun/>}</button>
    <DropdownMenu.Root><DropdownMenu.Trigger asChild><button type="button" className="round me" aria-label="Your account">{profile.name.slice(0,1).toUpperCase()}</button></DropdownMenu.Trigger>
     <DropdownMenu.Portal><DropdownMenu.Content className="menu" align="end" sideOffset={8}><div className="px-3 py-2.5"><b className="block">{profile.name}</b><small className="muted block">{profile.email}</small><span className="pill mt-2">{profile.role}</span></div>
      <DropdownMenu.Item onSelect={()=>onOpen('Sessions')}><KeyRound/>Your sessions</DropdownMenu.Item><DropdownMenu.Item onSelect={()=>onOpen('Notifications')}><Bell/>Notification settings</DropdownMenu.Item><DropdownMenu.Item onSelect={onSignOut}><LogOut/>Sign out</DropdownMenu.Item></DropdownMenu.Content></DropdownMenu.Portal></DropdownMenu.Root>
   </header>
   {group.pages.length>1&&<nav className="tabs" aria-label={'Pages in '+group.name} ref={tabs}>{group.pages.map(p=>{const Icon=PAGE_LOOK[p.name][0];return <button key={p.name} type="button" aria-current={p.name===page?'page':undefined} onClick={()=>onOpen(p.name)}><Icon aria-hidden="true"/>{p.name}</button>})}</nav>}
   <main className="page" key={page}>{children}<footer><span>GM SmartBus Enterprise · Gaurav Media Private Limited</span>{support&&<a href={'mailto:'+support}>Contact support</a>}</footer></main>
  </div>
  {finding&&<Finder profile={profile} onOpen={onOpen} onClose={closeFinder} onLook={changeLook} onSignOut={onSignOut}/>}
  {more&&<SideDrawer title="All pages" onClose={()=>setMore(false)}><div className="sheet-pages">{groups.map(g=><section key={g.name}><h3>{g.name}</h3><div className="set">{g.pages.map(p=><button key={p.name} type="button" aria-current={p.name===page?'page':undefined} onClick={()=>{setMore(false);onOpen(p.name)}}><PageTile page={p.name}/>{p.name}</button>)}</div></section>)}</div></SideDrawer>}
 </div>;
}
