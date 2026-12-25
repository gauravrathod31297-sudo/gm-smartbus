'use client';
import {useEffect,useRef,useState} from 'react';
import type {Map as MapLibreMap,Marker,StyleSpecification} from 'maplibre-gl';
import type {RoadNavigation} from '@/lib/road-navigation';
import {addBuildings} from '@/lib/3d-buildings';
import {satelliteStyle} from '@/lib/satellite-map';

type Position={device_id:string;name:string;registration:string;latitude:number|null;longitude:number|null;recorded_at:string|null};
type Stop={id:string;sequence?:number;name:string;latitude:number;longitude:number};

export function TrackingMap3D({locations,selected,stops,follow,onSelect,onStopSelect,navigation,satellite,street}:{street:{url:string;attribution:string};locations:Position[];selected:string|null;stops:Stop[];follow:boolean;onSelect:(id:string)=>void;onStopSelect:(stop:Stop)=>void;navigation:RoadNavigation|null;satellite:boolean}){
 const host=useRef<HTMLDivElement>(null),map=useRef<MapLibreMap|null>(null),markers=useRef<Marker[]>([]),lastPoint=useRef<[number,number]|null>(null);
 const [ready,setReady]=useState(false),[error,setError]=useState('');
 useEffect(()=>{let disposed=false;setReady(false);void import('maplibre-gl').then(({Map,NavigationControl,setWorkerUrl})=>{
  if(disposed||!host.current)return;
  setWorkerUrl('/maplibre-gl-worker.mjs');
  const instance=new Map({container:host.current,style:satellite?satelliteStyle(location.origin,street) as unknown as StyleSpecification:'https://tiles.openfreemap.org/styles/liberty',
   center:[72.6,22.9],zoom:6,pitch:55,maxPitch:70});
  instance.addControl(new NavigationControl({showCompass:true}),'top-right');
  instance.on('load',()=>{if(disposed)return;
   if(!satellite)addBuildings(instance);
   instance.addSource('road-route',{type:'geojson',data:{type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[]}}});
   instance.addLayer({id:'road-route-outline',type:'line',source:'road-route',paint:{'line-color':'#ffffff','line-width':10,'line-opacity':.9}});
   instance.addLayer({id:'road-route-line',type:'line',source:'road-route',paint:{'line-color':'#1d4ed8','line-width':6,'line-opacity':.95}});
   setReady(true)});
  instance.on('error',event=>{if(!disposed)setError(event.error?.message||'3D map unavailable')});
  map.current=instance;
 });return()=>{disposed=true;markers.current.forEach(marker=>marker.remove());markers.current=[];map.current?.remove();map.current=null}},[satellite]);
 useEffect(()=>{if(!ready||!map.current)return;let disposed=false;void import('maplibre-gl').then(({Marker,Popup})=>{
  if(disposed||!map.current)return;
  markers.current.forEach(marker=>marker.remove());markers.current=[];
  const add=(point:[number,number],label:string,kind:'bus'|'stop',click:()=>void)=>{
   const element=document.createElement('button');element.type='button';element.setAttribute('aria-label',label);
   element.className=kind==='bus'?'tracking-3d-bus':'tracking-3d-stop';
   element.textContent=kind==='bus'?'🚌':String(stops.find(stop=>stop.name===label)?.sequence||'•');
   element.addEventListener('click',click);
   const marker=new Marker({element,anchor:'bottom'}).setLngLat(point).setPopup(new Popup({offset:20}).setText(label)).addTo(map.current!);
   markers.current.push(marker);
  };
  for(const stop of stops){if(Number.isFinite(Number(stop.latitude))&&Number.isFinite(Number(stop.longitude)))
   add([Number(stop.longitude),Number(stop.latitude)],stop.name,'stop',()=>onStopSelect(stop))}
  for(const position of locations){if(position.latitude===null||position.longitude===null)continue;
   if(!Number.isFinite(Number(position.latitude))||!Number.isFinite(Number(position.longitude)))continue;
   add([Number(position.longitude),Number(position.latitude)],`${position.registration} · ${position.name}${position.recorded_at?' · '+new Date(position.recorded_at).toLocaleTimeString():''}`,'bus',()=>onSelect(position.device_id))}
 });return()=>{disposed=true}},[ready,locations,stops,onSelect,onStopSelect]);
 useEffect(()=>{if(!ready||!map.current)return;const position=locations.find(p=>p.device_id===selected&&p.latitude!==null&&p.longitude!==null);
  if(position){const next:[number,number]=[Number(position.longitude),Number(position.latitude)];
   if(follow){let bearing=map.current.getBearing();const previous=lastPoint.current;
    if(previous&&Math.hypot(next[0]-previous[0],next[1]-previous[1])>.00005){
     const lon=Math.cos(next[1]*Math.PI/180)*(next[0]-previous[0]);const lat=next[1]-previous[1];
     bearing=Math.atan2(lon,lat)*180/Math.PI;
    }
    map.current.easeTo({center:next,zoom:Math.max(map.current.getZoom(),16),pitch:60,bearing,duration:900});
   }else map.current.easeTo({center:next,zoom:Math.max(map.current.getZoom(),14),duration:700});
   lastPoint.current=next;
  }else if(stops.length){const stop=stops[0];map.current.easeTo({center:[Number(stop.longitude),Number(stop.latitude)],zoom:12,duration:700})}
 },[ready,selected,locations,stops,follow]);
 useEffect(()=>{if(!ready||!map.current)return;const source=map.current.getSource('road-route') as import('maplibre-gl').GeoJSONSource|undefined;
  source?.setData({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:navigation?.available?navigation.geometry||[]:[]}});
 },[ready,navigation]);
 return <><div ref={host} className="tracking-3d-map h-[420px] md:h-[540px] overflow-hidden rounded-xl border border-border" aria-label="3D bus and stops map" role="region"/>{error&&<p className="muted text-sm mt-2" role="status">{error}</p>}</>;
}
