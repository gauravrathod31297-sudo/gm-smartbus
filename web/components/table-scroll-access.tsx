'use client';

import {useEffect} from 'react';

/** Give every wide data table mouse-wheel and keyboard access, including drawers. */
export function TableScrollAccess(){
 useEffect(()=>{
  const prepare=()=>{
   document.querySelectorAll<HTMLElement>('.table-wrap').forEach(region=>{
    if(region.scrollWidth<=region.clientWidth+2)return;
    if(!region.hasAttribute('tabindex'))region.tabIndex=0;
    if(!region.hasAttribute('role'))region.setAttribute('role','region');
    if(!region.hasAttribute('aria-label'))region.setAttribute('aria-label','Data table; scroll horizontally to see more columns');
   });
  };
  const observer=new MutationObserver(prepare);
  observer.observe(document.body,{childList:true,subtree:true});
  prepare();
  const wheel=(event:WheelEvent)=>{
   if(event.defaultPrevented || Math.abs(event.deltaX)>=Math.abs(event.deltaY))return;
   const target=event.target;
   if(!(target instanceof Element))return;
   const region=target.closest<HTMLElement>('.table-wrap');
   if(!region || region.classList.contains('fleet-table-scroll'))return;
   if(region.scrollWidth<=region.clientWidth+2)return;
   if(target.closest('input,select,textarea,[role="combobox"]'))return;
   const distance=event.deltaY*(event.deltaMode===1?16:event.deltaMode===2?region.clientWidth:1);
   const next=Math.max(0,Math.min(region.scrollWidth-region.clientWidth,region.scrollLeft+distance));
   if(Math.abs(next-region.scrollLeft)<1)return;
   event.preventDefault();
   region.scrollLeft=next;
  };
  document.addEventListener('wheel',wheel,{passive:false});
  return()=>{observer.disconnect();document.removeEventListener('wheel',wheel)};
 },[]);
 return null;
}
