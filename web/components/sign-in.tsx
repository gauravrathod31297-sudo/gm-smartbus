'use client';
import {useEffect,useRef,useState,type ComponentProps,type FormEvent,type KeyboardEvent,type ReactNode} from 'react';
import {ArrowRight,Building2,BusFront,CircleCheck,Eye,EyeOff,KeyRound,LockKeyhole,Mail,Moon,Phone,RotateCcwKey,Sun,UserRound,type LucideIcon} from 'lucide-react';
import {api} from '@/lib/api';
import {useLook} from '@/lib/look';
import {RouteMap} from '@/components/route-map';
import {Tile,type Tone} from '@/components/ui/tile';

type AppMode='platform'|'client'|null;
type Way='signin'|'signup'|'reset';
type Challenge={challenge_id:string;workspace:string};
const WAYS:[Way,string,LucideIcon,Tone][]=[['signin','Sign in',KeyRound,'violet'],['reset','Reset password',RotateCcwKey,'amber'],['signup','New company',Building2,'teal']];
const digits=(text:string,most:number)=>text.replace(/\D/g,'').slice(0,most);

function Field({icon:Icon,label,end,...input}:{icon:LucideIcon;label:string;end?:ReactNode}&ComponentProps<'input'>){
 return <label>{label}<span className="in"><Icon aria-hidden="true"/><input aria-label={label} className={end?'has-end':''} {...input}/>{end}</span></label>;
}

function Secret({label,value,set,...input}:{label:string;value:string;set:(value:string)=>void}&Omit<ComponentProps<'input'>,'value'>){
 const [open,setOpen]=useState(false),[caps,setCaps]=useState(false);
 return <div className="grid gap-2"><Field icon={LockKeyhole} label={label} required type={open?'text':'password'} value={value} onChange={e=>set(e.target.value)} onKeyUp={e=>setCaps(Boolean(e.getModifierState?.('CapsLock')))} {...input}
  end={<button type="button" aria-label={`${open?'Hide':'Show'} ${input.name==='repeat'?'repeated password':'password'}`} onClick={()=>setOpen(!open)}>{open?<EyeOff/>:<Eye/>}</button>}/>{caps&&<small className="say">Caps Lock is on.</small>}</div>;
}

/** One box for each digit. The last digit calls done. */
function Cells({label,count,value,set,done,...input}:{label:string;count:number;value:string;set:(value:string)=>void;done?:(value:string)=>void}&Omit<ComponentProps<'input'>,'value'>){
 return <label>{label}<span className="cells"><input aria-label={label} required inputMode="numeric" autoComplete="one-time-code" pattern={`[0-9]{${count}}`} value={value} onChange={e=>{const next=digits(e.target.value,count);set(next);if(next.length===count&&next!==value)done?.(next)}} {...input}/>
  {Array.from({length:count},(_,i)=><i key={i} aria-hidden="true" data-on={i===Math.min(value.length,count-1)||undefined}>{value[i]}</i>)}</span></label>;
}

/** The server decides everything; this page only collects what it asks for. */
export function SignIn({onLogin,appMode,roleError}:{onLogin:()=>void;appMode:AppMode;roleError:string}){
 const [look,changeLook]=useLook();
 const [way,setWay]=useState<Way>('signin'),[challenge,setChallenge]=useState<Challenge|null>(null),[sent,setSent]=useState(false);
 const [email,setEmail]=useState(''),[password,setPassword]=useState(''),[repeat,setRepeat]=useState(''),[code,setCode]=useState('');
 const [error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[wait,setWait]=useState(0);
 const working=useRef(false);

 useEffect(()=>{ // the link in a reset e-mail
  const q=new URLSearchParams(window.location.search),reset=q.get('reset'),workspace=q.get('workspace'),address=q.get('email');
  if(!reset||!workspace||!address)return;
  setWay('reset');setChallenge({challenge_id:reset,workspace});setEmail(address);
  const app=q.get('app');window.history.replaceState({},'',window.location.pathname+(app==='platform'||app==='client'?'?app='+app:''));
 },[]);
 useEffect(()=>{if(!wait)return;const timer=setTimeout(()=>setWait(wait-1),1000);return()=>clearTimeout(timer)},[wait]);

 const clear=()=>{setChallenge(null);setPassword('');setRepeat('');setCode('');setError('');setNotice('');setSent(false);setWait(0)};
 const choose=(next:Way)=>{clear();setWay(next)};
 async function run(work:()=>Promise<void>){
  if(working.current)return; // the last digit and Enter together are one try
  working.current=true;setBusy(true);setError('');setNotice('');
  try{await work()}catch(e){setCode('');setError((e as Error).message)}
  working.current=false;setBusy(false);
 }
 const form=(work:()=>Promise<void>)=>(e:FormEvent)=>{e.preventDefault();void run(work)};
 async function sendCode(){
  const reply=way==='reset'?await api<Challenge>('/auth/challenge','POST',{email,purpose:'reset'}):await api<Challenge>('/auth/login','POST',{email,password});
  setChallenge(reply);setCode('');setWait(60);setNotice(way==='reset'?'If this account exists, a reset code has been emailed.':'Check your email for the login code.');
 }
 const enter=(token:string)=>run(async()=>{await api('/auth/verify','POST',{...challenge,token,password});setPassword('');onLogin()});
 async function saveNew(){
  if(password!==repeat)throw new Error('New passwords do not match.');
  await api('/auth/verify','POST',{...challenge,token:code,password});
  choose('signin');setNotice('Password reset. Sign in with your new password; an email code will follow.');
 }
 const keys=(e:KeyboardEvent<HTMLDivElement>)=>{
  const move={ArrowRight:1,ArrowLeft:-1}[e.key];if(!move)return;
  const next=(ways.findIndex(([id])=>id===way)+move+ways.length)%ways.length;
  choose(ways[next][0]);(e.currentTarget.children[next] as HTMLElement).focus();
 };
 const ways=WAYS.filter(([id])=>id!=='signup'||!appMode); // the administrator apps are for existing accounts
 const problem=error||(!challenge&&!notice?roleError:'');
 const go=(text:string,Icon=ArrowRight)=><button className="go" disabled={busy}>{busy?'One moment…':text}{!busy&&<Icon size={17} aria-hidden="true"/>}</button>;
 const again=<button type="button" className="plain" disabled={busy||wait>0} onClick={()=>void run(sendCode)}>{wait?`Send again in ${wait} s`:'Send a new code'}</button>;
 const mail=<Field icon={Mail} label="Email address" required type="email" autoComplete="username" autoCapitalize="none" placeholder="you@company.com" value={email} onChange={e=>setEmail(e.target.value)}/>;

 const [title,note]=way==='signup'?['Create a company account','Tell us about your company. After approval you get your own separate workspace.']
  :way==='reset'?['Reset your password',challenge?`Enter the 8 digits sent to ${email}. They work for 10 minutes.`:'We send an 8-digit code to your email.']
  :challenge?['One more step',`Enter the 6 digits sent to ${email}. They work for 10 minutes.`]:['Welcome back','Sign in to your transport workspace.'];
 const strong=[password.length>=14,/[a-z]/.test(password)&&/[A-Z]/.test(password),/\d/.test(password)||/[^\w\s]/.test(password)];

 let body;
 if(way==='signup')body=sent?<div className="wait"><Tile icon={CircleCheck} tone="green" size="huge"/><b>Application received</b><p className="say">The platform administrator reviews it. You get an email when your workspace is ready.</p><button type="button" className="plain" onClick={()=>choose('signin')}>Back to sign in</button></div>
  :<form onSubmit={e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));void run(async()=>{await api('/signup','POST',data);setSent(true)})}}>
   <Field icon={Building2} label="Company name" name="company_name" required minLength={2} maxLength={150} autoComplete="organization"/>
   <Field icon={UserRound} label="Your name" name="contact_name" required minLength={2} maxLength={100} autoComplete="name"/>
   <Field icon={Mail} label="Contact email" name="contact_email" required type="email" autoComplete="email" autoCapitalize="none"/>
   <Field icon={Phone} label="Phone" name="contact_phone" required type="tel" minLength={7} maxLength={30} pattern="[+0-9 ().\-]+" title="Digits, spaces, +, ( ) and -" autoComplete="tel"/>
   <label>What do you need? (optional)<textarea name="notes" maxLength={1000} placeholder="For example: 12 buses, two shifts" style={{minHeight:76}}/></label>{go('Send application')}
  </form>;
 else if(way==='reset')body=challenge?<form key="new" onSubmit={form(saveNew)}>
   <Cells label="8-digit reset code" count={8} value={code} set={setCode} autoFocus/>
   <Secret label="New password (14+ characters)" value={password} set={setPassword} autoComplete="new-password" minLength={14} maxLength={256}/>
   <div className="strength" role="img" aria-label={`Password strength: ${strong.filter(Boolean).length} of 3`}>{strong.map((on,i)=><i key={i} data-on={on||undefined}/>)}</div>
   <Secret label="Repeat new password" name="repeat" value={repeat} set={setRepeat} autoComplete="new-password" minLength={14} maxLength={256}/>
   {go('Save new password')}{again}
  </form>:<form key="ask" onSubmit={form(sendCode)}>{mail}{go('Send reset email',Mail)}</form>;
 else body=challenge?<form key="code" onSubmit={e=>{e.preventDefault();void enter(code)}}>
   <Cells label="6-digit login code" count={6} value={code} set={setCode} done={token=>void enter(token)} autoFocus/>
   <p className="say">Nothing in the inbox? Look in Spam, and check the address above.</p>{go('Verify and continue')}{again}
   <button type="button" className="plain" onClick={()=>choose('signin')}>Start again</button>
  </form>:<form key="password" onSubmit={form(sendCode)}>{mail}<Secret label="Password" value={password} set={setPassword} autoComplete="current-password" maxLength={256}/>{go('Send login code')}
   <button type="button" className="plain" onClick={()=>choose('reset')}>Forgot the password?</button></form>;

 return <main className="gate"><div className="sky" aria-hidden="true"/>
  <section className="scene"><h2>Every bus. Every stop.<br/><em>One clear view.</em></h2><p>Buses, drivers, routes and spoken stops of your company, in its own separate workspace.</p><RouteMap names/></section>
  <section className="enter" aria-label="Sign in">
   <div className="who"><Tile icon={BusFront} tone="violet"/><span>GM SmartBus<small>{appMode==='platform'?'Super Admin console':appMode==='client'?'Client Admin console':'Enterprise'}</small></span><button type="button" className="round" aria-label="Light or dark" onClick={changeLook}>{look==='light'?<Moon/>:<Sun/>}</button></div>
   {!challenge&&!sent&&<div className="ways" role="tablist" aria-label="What do you want to do?" onKeyDown={keys}>{ways.map(([id,name,icon,tone])=><button key={id} type="button" role="tab" aria-selected={way===id} tabIndex={way===id?0:-1} onClick={()=>choose(id)}><Tile icon={icon} tone={tone}/>{name}</button>)}</div>}
   <h1>{title}</h1><p className="note">{note}</p>
   {problem&&<p className="error mb-4" role="alert">{problem}</p>}{notice&&<p className="success mb-4" role="status">{notice}</p>}
   {body}
   <footer><span>Developed by Gaurav Media Private Limited</span></footer>
  </section></main>;
}
