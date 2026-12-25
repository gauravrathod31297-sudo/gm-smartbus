'use client';
import {useEffect,useRef} from 'react';
import type {Map as LeafletMap,CircleMarker} from 'leaflet';

export function StopMap({latitude,longitude,onPick}:{latitude?:number;longitude?:number;onPick:(lat:number,lon:number)=>void}){
 const element=useRef<HTMLDivElement>(null),map=useRef<LeafletMap|null>(null),pin=useRef<CircleMarker|null>(null);
 useEffect(()=>{let disposed=false;void import('leaflet').then(L=>{
  if(disposed||!element.current||map.current)return;
  const center:[number,number]=[latitude??23.0225,longitude??72.5714];
  const instance=L.map(element.current,{scrollWheelZoom:false}).setView(center,latitude===undefined?11:16);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',maxZoom:19}).addTo(instance);
  instance.on('click',event=>onPick(Number(event.latlng.lat.toFixed(6)),Number(event.latlng.lng.toFixed(6))));
  map.current=instance;
  if(latitude!==undefined&&longitude!==undefined)pin.current=L.circleMarker([latitude,longitude],{radius:9,color:'#047857',fillColor:'#10b981',fillOpacity:.85}).addTo(instance);
 });return()=>{disposed=true;map.current?.remove();map.current=null;pin.current=null}},[]);
 useEffect(()=>{if(!map.current||latitude===undefined||longitude===undefined)return;void import('leaflet').then(L=>{
  if(!map.current)return;pin.current?.remove();pin.current=L.circleMarker([latitude,longitude],{radius:9,color:'#047857',fillColor:'#10b981',fillOpacity:.85}).addTo(map.current);
  map.current.setView([latitude,longitude],15);
 })},[latitude,longitude]);
 return <div ref={element} className="h-72 rounded-lg border border-border z-0" aria-label="Map for selecting a bus stop"/>;
}
