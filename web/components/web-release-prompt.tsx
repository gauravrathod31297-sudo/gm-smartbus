'use client';
import {useEffect,useState} from 'react';
import {currentBuild} from '@/lib/build-info';

export function WebReleasePrompt(){
 const [available,setAvailable]=useState<'update'|'rollback'|null>(null);
 useEffect(()=>{if(window.location.pathname==='/device-test')return;let alive=true;
  const check=async()=>{try{const response=await fetch('/build-info.json?check='+Date.now(),{cache:'no-store'});
   if(!response.ok)return;const release=await response.json();if(alive&&typeof release.id==='string'&&release.id!==currentBuild.id)setAvailable(release.action==='rollback'?'rollback':'update')}
   catch{/* Keep the current dashboard usable when offline. */}};
  const onResume=()=>{if(document.visibilityState==='visible')void check()};void check();
  const timer=setInterval(()=>void check(),5*60*1000);document.addEventListener('visibilitychange',onResume);window.addEventListener('online',onResume);
  return()=>{alive=false;clearInterval(timer);document.removeEventListener('visibilitychange',onResume);window.removeEventListener('online',onResume)};
 },[]);
 if(!available)return null;
 return <div className="fixed inset-0 z-[100] grid place-items-center bg-(--veil) p-4" role="dialog" aria-modal="true" aria-label={available==='rollback'?'Dashboard rollback available':'Dashboard update available'}><div className="w-full max-w-sm rounded-2xl bg-popover border p-6 shadow-xl"><h2 className="text-xl font-bold">{available==='rollback'?'Stable dashboard rollback ready':'Dashboard update available'}</h2><p className="mt-2 text-sm text-muted-foreground">{available==='rollback'?'The platform has restored a stable dashboard release. Reload to use it.':'A newer dashboard release is ready. Reload to use it.'}</p><div className="mt-5 flex justify-end gap-3"><button type="button" className="rounded-xl border px-4 py-2" onClick={()=>setAvailable(null)}>Later</button><button type="button" className="rounded-xl bg-primary px-4 py-2 font-semibold text-white" onClick={()=>window.location.reload()}>Reload now</button></div></div></div>;
}
