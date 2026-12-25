'use client';
import {useCallback,useEffect,useRef,useState} from 'react';
import {api} from '@/lib/api';

export type Loaded<T>={data?:T;error?:string};

/** Loads several addresses side by side. One that fails does not hide the others; false means "not allowed, do not ask". */
export function useLoad<T extends Record<string,unknown>>(paths:{[K in keyof T]:string|false},every=30000){
 const [state,setState]=useState<{[K in keyof T]?:Loaded<T[K]>}>({});
 const [busy,setBusy]=useState(true);
 const key=JSON.stringify(paths),alive=useRef(true);
 const reload=useCallback(async()=>{
  setBusy(true);
  await Promise.all(Object.entries(JSON.parse(key) as Record<string,string|false>).map(async([name,path])=>{
   if(!path)return;
   try{const data=await api(path);if(alive.current)setState(old=>({...old,[name]:{data}}))}
   catch(e){if(alive.current)setState(old=>({...old,[name]:{data:old[name as keyof T]?.data,error:(e as Error).message}}))}
  }));
  if(alive.current)setBusy(false);
 },[key]);
 useEffect(()=>{
  alive.current=true;void reload();
  const timer=setInterval(()=>{if(document.visibilityState==='visible')void reload()},every);
  return()=>{alive.current=false;clearInterval(timer)};
 },[reload,every]);
 return {state,busy,reload};
}
