'use client';
import {useEffect,useRef,useState} from 'react';
import type {Map as MapLibreMap,Marker} from 'maplibre-gl';
import type {RoadNavigation} from '@/lib/road-navigation';
import {addBuildings} from '@/lib/3d-buildings';

type Point={latitude:number;longitude:number};
export function DeviceNavigationMap({position,stops,navigation}:{position:Point|null;stops:(Point&{name:string;sequence:number})[];navigation:RoadNavigation|null}){
 const host=useRef<HTMLDivElement>(null),map=useRef<MapLibreMap|null>(null),pins=useRef<Marker[]>([]);
 const [ready,setReady]=useState(false),[error,setError]=useState('');
 useEffect(()=>{let disposed=false;void import('maplibre-gl').then(({Map,NavigationControl,setWorkerUrl})=>{
  if(disposed||!host.current)return;setWorkerUrl('/maplibre-gl-worker.mjs');
  const instance=new Map({container:host.current,style:'https://tiles.openfreemap.org/styles/liberty',center:[72.6,22.9],zoom:6,pitch:60,maxPitch:70});
  instance.addControl(new NavigationControl({showCompass:true}),'top-right');
  instance.on('load',()=>{if(disposed)return;addBuildings(instance);instance.addSource('device-road',{type:'geojson',data:{type:'Feature',properties:{},geometry:{type:'LineString',coordinates:[]}}});
   instance.addLayer({id:'device-road-edge',type:'line',source:'device-road',paint:{'line-color':'#fff','line-width':11}});
   instance.addLayer({id:'device-road-line',type:'line',source:'device-road',paint:{'line-color':'#2563eb','line-width':7}});setReady(true)});
  instance.on('error',event=>{if(!disposed)setError(event.error?.message||'Map unavailable')});map.current=instance;
 });return()=>{disposed=true;pins.current.forEach(pin=>pin.remove());pins.current=[];map.current?.remove();map.current=null}},[]);
 useEffect(()=>{if(!ready||!map.current)return;const instance=map.current;const source=instance.getSource('device-road') as import('maplibre-gl').GeoJSONSource|undefined;
  source?.setData({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:navigation?.available?navigation.geometry||[]:[]}});
  pins.current.forEach(pin=>pin.remove());pins.current=[];
  void import('maplibre-gl').then(({Marker,Popup})=>{if(!map.current||map.current!==instance)return;
   for(const stop of stops){const el=document.createElement('span');el.className='tracking-3d-stop';el.textContent=String(stop.sequence);
    pins.current.push(new Marker({element:el}).setLngLat([stop.longitude,stop.latitude]).setPopup(new Popup().setText(stop.name)).addTo(instance))}
   if(position){const snapped=navigation?.available&&navigation.snapped_origin&&Number(navigation.snap_distance_m)<60?navigation.snapped_origin:[position.longitude,position.latitude] as [number,number];
    const el=document.createElement('span');el.className='tracking-3d-bus';el.textContent='🚌';pins.current.push(new Marker({element:el}).setLngLat(snapped).addTo(instance));
    instance.easeTo({center:snapped,zoom:Math.max(instance.getZoom(),16),pitch:60,duration:750})}
   else if(stops.length)instance.easeTo({center:[stops[0].longitude,stops[0].latitude],zoom:13,duration:700});
  });
 },[ready,position?.latitude,position?.longitude,stops,navigation]);
 return <><div ref={host} className="h-[360px] overflow-hidden rounded-2xl" role="region" aria-label="Road map with bus and ordered stops"/>{error&&<p className="mt-2 text-sm text-warn">{error}</p>}</>;
}
