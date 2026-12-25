'use client';
import {useCallback,useEffect,useState} from 'react';
import {Administration,type Branding} from '@/components/administration';
import {Applications} from '@/components/applications';
import {ClientOverview} from '@/components/client-overview';
import {Deployment} from '@/components/deployment';
import {Fleet} from '@/components/fleet';
import {LiveTracking} from '@/components/live-tracking';
import {Notifications} from '@/components/notifications';
import {OsDownloadPrompt} from '@/components/os-download-prompt';
import {PlatformOverview} from '@/components/platform-overview';
import {QuickSetup} from '@/components/quick-setup';
import {Reports} from '@/components/reports';
import {Routes} from '@/components/routes';
import {Sessions} from '@/components/sessions';
import {Shell} from '@/components/shell';
import {SignIn} from '@/components/sign-in';
import {TableScrollAccess} from '@/components/table-scroll-access';
import {api,type Profile} from '@/lib/api';
import {useFacts} from '@/lib/facts';
import {hashOf,pageFromHash,visiblePages} from '@/lib/pages';

type AppMode='platform'|'client'|null;
const ROLE_ERROR={platform:'Use a Super Admin account in this app.',client:'Use a Client Admin account in this app.'};

export default function Home(){
 const [profile,setProfile]=useState<Profile|null>(null),[loading,setLoading]=useState(true),[appMode,setAppMode]=useState<AppMode>(null),[roleError,setRoleError]=useState('');
 async function load(mode=appMode){
  try{
   const user=await api<Profile>('/auth/me');
   const wrong=mode==='platform'?user.code!=='platform':mode==='client'&&(user.code==='platform'||user.role!=='Client Admin');
   if(mode&&wrong){await api('/auth/logout','POST',{},user.csrf).catch(()=>{});setProfile(null);setRoleError(ROLE_ERROR[mode])}
   else{setRoleError('');setProfile(user)}
  }catch{setProfile(null)}finally{setLoading(false)}
 }
 useEffect(()=>{
  const asked=new URLSearchParams(window.location.search).get('app'),mode:AppMode=asked==='platform'||asked==='client'?asked:null;
  setAppMode(mode);const expired=()=>setProfile(null);window.addEventListener('gm:session-expired',expired);void load(mode);
  return()=>window.removeEventListener('gm:session-expired',expired);
 },[]);
 if(loading)return <main className="grid min-h-dvh place-items-center"><span className="muted" role="status">Opening your workspace…</span></main>;
 return <div className={profile?'frame':'flex min-h-dvh flex-col'}><OsDownloadPrompt role={profile?.code==='platform'?'platform':profile?'client':null}/>
  {profile?<><TableScrollAccess/><Dashboard key={profile.id} profile={profile} onLogout={()=>setProfile(null)}/></>:<SignIn onLogin={()=>void load()} appMode={appMode} roleError={roleError}/>}</div>;
}

const FLEET=['Buses','Drivers','Devices'];
const ADMINISTRATION=['Clients','Users','Roles','SMTP','Branding','Licence','Email delivery','Audit logs','Announcements'];

function Dashboard({profile,onLogout}:{profile:Profile;onLogout:()=>void}){
 const [page,setPage]=useState(()=>pageFromHash(window.location.hash,profile)),[error,setError]=useState('');
 const [branding,setBranding]=useState<Branding>({display_name:'GM SmartBus',accent_color:'#6d4bf6',support_email:null}),[workspace,setWorkspace]=useState('');
 const facts=useFacts(profile);
 useEffect(()=>{api<Branding>('/settings/branding').then(setBranding).catch(()=>{})},[]);
 useEffect(()=>{ // the address names the page, so Back, bookmarks and reload work
  const follow=()=>setPage(pageFromHash(window.location.hash,profile));
  window.addEventListener('hashchange',follow);return()=>window.removeEventListener('hashchange',follow);
 },[profile]);
 useEffect(()=>{setError('');document.title=`${page} · GM SmartBus`},[page]);
 const onOpen=useCallback((name:string)=>{window.location.hash=hashOf(name)},[]);
 const go={onOpen,canOpen:(name:string)=>visiblePages(profile).some(p=>p.name===name)};
 const signOut=useCallback(async()=>{try{await api('/auth/logout','POST',{},profile.csrf);onLogout()}catch(e){setError((e as Error).message)}},[profile.csrf,onLogout]);
 const scope={profile,workspace,onWorkspace:setWorkspace};
 return <Shell profile={profile} name={branding.display_name} color={branding.accent_color} support={branding.support_email} page={page} attention={facts.attention} onOpen={onOpen} onSignOut={signOut}>
  {error&&<p className="error" role="alert">{error}</p>}
  {page==='Overview'&&(profile.code==='platform'?<PlatformOverview profile={profile} facts={facts} go={go}/>:<ClientOverview profile={profile} facts={facts} go={go}/>)}
  {FLEET.includes(page)&&<Fleet page={page} {...scope}/>}
  {page==='Complete setup'&&<QuickSetup {...scope} onOpen={onOpen}/>}
  {page==='Routes & stops'&&<Routes {...scope}/>}
  {page==='Live tracking'&&<LiveTracking key={workspace} {...scope}/>}
  {page==='Reports'&&<Reports {...scope}/>}
  {page==='Notifications'&&<Notifications {...scope}/>}
  {page==='Downloads'&&<Deployment profile={profile}/>}
  {page==='Applications'&&<Applications profile={profile}/>}
  {page==='Sessions'&&<Sessions profile={profile}/>}
  {ADMINISTRATION.includes(page)&&<Administration page={page} profile={profile} onBranding={setBranding}/>}
 </Shell>;
}
