import {BusFront,MapPinned,Megaphone,Router,IdCard} from 'lucide-react';
import {Tile} from '@/components/ui/tile';

const ROAD='M34 352 C108 352 104 268 182 262 S286 330 352 272 S408 142 526 118';
const STOPS=[[34,352],[182,262],[352,272],[526,118]];
const NAMES=[[MapPinned,'green','Live map','6%','30%'],[IdCard,'cyan','Drivers','66%','8%'],[Megaphone,'amber','Announcements','70%','62%'],[Router,'indigo','Bus computers','20%','88%']] as const;

/** Drawing for the eye only: a bus going from stop to stop. It shows no real position. */
export function RouteMap({names=false}:{names?:boolean}){
 return <div className="route-map" aria-hidden="true">
  <svg viewBox="0 0 560 430">
   <defs>
    <pattern id="rm-dots" width="15" height="15" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.6" fill="var(--c1)" opacity=".75"/></pattern>
    <radialGradient id="rm-fade"><stop offset=".35" stopColor="#fff"/><stop offset="1" stopColor="#fff" stopOpacity="0"/></radialGradient>
    <mask id="rm-mask"><ellipse cx="285" cy="230" rx="285" ry="205" fill="url(#rm-fade)"/></mask>
    <linearGradient id="rm-road" x1="0" x2="1"><stop stopColor="#8b6cff"/><stop offset=".55" stopColor="#4fa3ff"/><stop offset="1" stopColor="#22d3ee"/></linearGradient>
    <linearGradient id="rm-bus" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#4fa3ff"/><stop offset="1" stopColor="#3b43e0"/></linearGradient>
    <filter id="rm-glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="9"/></filter>
   </defs>
   <rect width="560" height="430" fill="url(#rm-dots)" mask="url(#rm-mask)"/>
   <g fill="none" stroke="var(--tx)" strokeOpacity=".13" strokeWidth="7" strokeLinecap="round" mask="url(#rm-mask)"><path d="M10 170 C150 150 210 200 330 150 S470 230 560 250"/><path d="M130 40 C170 150 150 300 230 420"/><path d="M430 20 C380 130 450 290 420 420"/></g>
   <path d={ROAD} fill="none" stroke="url(#rm-road)" strokeWidth="14" strokeLinecap="round" opacity=".6" filter="url(#rm-glow)"/>
   <path id="rm-path" d={ROAD} fill="none" stroke="url(#rm-road)" strokeWidth="8" strokeLinecap="round"/>
   <path d={ROAD} fill="none" stroke="#fff" strokeOpacity=".75" strokeWidth="1.6" strokeDasharray="7 11"/>
   {STOPS.map(([x,y])=><g key={x}><circle cx={x} cy={y} r="15" fill="var(--c2)" opacity=".22"/><circle cx={x} cy={y} r="8" fill="#fff" stroke="#3b7bff" strokeWidth="4"/></g>)}
   <g className="bus"><circle r="38" fill="#4fa3ff" opacity=".2"/><rect x="-25" y="-25" width="50" height="50" rx="16" fill="url(#rm-bus)"/><rect x="-24" y="-24" width="48" height="24" rx="15" fill="#fff" opacity=".2"/><BusFront x={-14} y={-14} width={28} height={28} color="#fff"/></g>
  </svg>
  {names&&NAMES.map(([icon,tone,name,left,top],i)=><span key={name} className="float" style={{left,top,['--n' as string]:i}}><Tile icon={icon} tone={tone} size="small"/>{name}</span>)}
 </div>;
}
