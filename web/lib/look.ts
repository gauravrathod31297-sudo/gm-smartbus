'use client';
import {useEffect,useState} from 'react';
import {LOOK_KEY} from '@/lib/look-script';

export type Look='dark'|'light';

export function useLook():[Look,()=>void]{
 const [look,setLook]=useState<Look>('dark');
 useEffect(()=>{setLook(document.documentElement.dataset.look==='light'?'light':'dark')},[]);
 const change=()=>{const next=document.documentElement.dataset.look==='light'?'dark':'light';document.documentElement.dataset.look=next;setLook(next);try{localStorage.setItem(LOOK_KEY,next)}catch{/* private browsing: only for this visit */}};
 return [look,change];
}
