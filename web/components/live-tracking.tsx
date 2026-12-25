'use client';
import {useCallback,useEffect,useRef,useState,type FormEvent} from 'react';
import type {Map as LeafletMap,CircleMarker,LayerGroup,TileLayer} from 'leaflet';
import {BusFront,MapPin,Navigation,Radio,RefreshCw} from 'lucide-react';
import {api,type Profile} from '@/lib/api';
import {Button} from '@/components/ui/button';
import {TrackingMap3D} from '@/components/tracking-map-3d';
import {navigationQuery,nextInstruction,type RoadNavigation} from '@/lib/road-navigation';
import {satelliteLayer,satelliteTileUrl} from '@/lib/satellite-map';

type Device={id:string;name:string;bus_registration:string|null;connection_status:string;gps_enabled:boolean|null};
type Position={device_id:string;name:string;registration:string;latitude:number|null;longitude:number|null;speed_mps:number|null;recorded_at:string|null};
type Stop={id:string;sequence?:number;name:string;latitude:number;longitude:number};
type ActiveRoute={trip_id:string|null;device_id:string;bus_id:string;direction:string;route_name:string;route_code:string;bus_registration:string;stops:Stop[]};
type Company={code:string;name:string;status:string};
const fresh=(time:string|null)=>{if(!time)return false;const age=Date.now()-new Date(time).getTime();return age>=-30000&&age<90000};
const coords=(p:Position|Stop):[number,number]=>[Number(p.latitude),Number(p.longitude)];
const tileUrl=process.env.NEXT_PUBLIC_MAP_TILE_URL||'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const tileAttribution=process.env.NEXT_PUBLIC_MAP_TILE_ATTRIBUTION||'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function TrackingMap({locations,route,selected,onSelect,follow,stops,onStopSelect,navigation,satellite}:{locations:Position[];route:ActiveRoute|undefined;selected:string|null;onSelect:(id:string)=>void;follow:boolean;stops:Stop[];onStopSelect:(stop:Stop)=>void;navigation:RoadNavigation|null;satellite:boolean}){
 const host=useRef<HTMLDivElement>(null),map=useRef<LeafletMap|null>(null),baseLayer=useRef<TileLayer|LayerGroup|null>(null),markers=useRef<Map<string,CircleMarker>>(new Map()),routeLayer=useRef<LayerGroup|null>(null),stopLayer=useRef<LayerGroup|null>(null);
 const [ready,setReady]=useState(false),[tileError,setTileError]=useState(false);
 const fitted=useRef(false);
 useEffect(()=>{let disposed=false;void import('leaflet').then(L=>{if(disposed||!host.current)return;
  const instance=L.map(host.current,{scrollWheelZoom:false}).setView([22.9,72.6],6);
  const tiles=L.tileLayer(tileUrl,{attribution:tileAttribution,maxZoom:19});
  tiles.on('tileerror',()=>{if(!disposed)setTileError(true)});
  tiles.on('tileload',()=>{if(!disposed)setTileError(false)});
  tiles.addTo(instance);baseLayer.current=tiles;map.current=instance;stopLayer.current=L.layerGroup().addTo(instance);routeLayer.current=L.layerGroup().addTo(instance);setReady(true);
 });return()=>{disposed=true;markers.current.forEach(m=>m.remove());markers.current.clear();stopLayer.current?.remove();routeLayer.current?.remove();map.current?.remove();map.current=null;baseLayer.current=null;routeLayer.current=null;stopLayer.current=null}},[]);
 useEffect(()=>{if(!ready||!map.current)return;let disposed=false;void import('leaflet').then(L=>{if(disposed||!map.current)return;
  const street=L.tileLayer(tileUrl,{attribution:tileAttribution,maxNativeZoom:19,maxZoom:22});
  const next=L.layerGroup(satellite?[street,L.tileLayer(satelliteTileUrl,satelliteLayer())]:[street]);
  next.eachLayer(layer=>{layer.on('tileerror',()=>{if(!disposed)setTileError(true)});layer.on('tileload',()=>{if(!disposed)setTileError(false)})});
  next.addTo(map.current);baseLayer.current?.remove();baseLayer.current=next;
 });return()=>{disposed=true}},[ready,satellite]);
 useEffect(()=>{if(!ready||!map.current||!stopLayer.current)return;let disposed=false;void import('leaflet').then(L=>{if(disposed||!map.current||!stopLayer.current)return;
  stopLayer.current.clearLayers();for(const stop of stops){if(!Number.isFinite(Number(stop.latitude))||!Number.isFinite(Number(stop.longitude)))continue;
   L.circleMarker(coords(stop),{radius:5,color:'#475569',weight:2,fillColor:'#ffffff',fillOpacity:1})
    .bindTooltip(stop.name).on('click',()=>onStopSelect(stop)).addTo(stopLayer.current)}
 });return()=>{disposed=true}},[stops,ready,onStopSelect]);
 useEffect(()=>{if(!ready||!map.current)return;let disposed=false;void import('leaflet').then(L=>{if(disposed||!map.current)return;
  const valid=locations.filter(p=>p.latitude!==null&&p.longitude!==null);
  const ids=new Set(valid.map(p=>p.device_id));markers.current.forEach((m,id)=>{if(!ids.has(id)){m.remove();markers.current.delete(id)}});
  for(const p of valid){const point=coords(p),active=fresh(p.recorded_at),chosen=selected===p.device_id;
   const color=active?'#047857':'#94a3b8';let marker=markers.current.get(p.device_id);
   if(!marker){marker=L.circleMarker(point,{radius:chosen?13:10,color:'#ffffff',weight:3,fillColor:color,fillOpacity:1}).addTo(map.current);marker.on('click',()=>onSelect(p.device_id));markers.current.set(p.device_id,marker)}
   else marker.setLatLng(point).setStyle({radius:chosen?13:10,fillColor:color});
   const label=document.createElement('span');label.textContent=`${p.registration} · ${active?'Live':'Last known'} · ${p.name}`;marker.bindTooltip(label);
  }
  if(!fitted.current&&valid.length){map.current.fitBounds(L.latLngBounds(valid.map(coords)),{padding:[45,45],maxZoom:14});fitted.current=true}
  if(follow&&selected){const p=valid.find(item=>item.device_id===selected);if(p)map.current.panTo(coords(p))}
 });return()=>{disposed=true}},[locations,ready,selected,follow,onSelect]);
 useEffect(()=>{if(!ready||!map.current||!routeLayer.current)return;let disposed=false;void import('leaflet').then(L=>{if(disposed||!map.current||!routeLayer.current)return;
  routeLayer.current.clearLayers();const points=route?.stops.filter(s=>Number.isFinite(Number(s.latitude))&&Number.isFinite(Number(s.longitude)))||[];
  if(navigation?.available&&navigation.geometry?.length)L.polyline(navigation.geometry.map(([lon,lat]):[number,number]=>[lat,lon]),{color:'#2563eb',weight:6,opacity:.9}).addTo(routeLayer.current);
  for(const stop of points){const icon=L.divIcon({className:'',html:`<span style="display:grid;place-items:center;width:28px;height:28px;border:2px solid #2563eb;border-radius:50%;background:#fff;color:#1d4ed8;font:bold 12px sans-serif;box-shadow:0 2px 8px #0003">${stop.sequence}</span>`,iconSize:[28,28],iconAnchor:[14,14]});
   L.marker(coords(stop),{icon}).bindTooltip(stop.name).on('click',()=>onStopSelect(stop)).addTo(routeLayer.current)}
  const bus=locations.find(p=>p.device_id===selected&&p.latitude!==null&&p.longitude!==null);
  if(bus)map.current.setView(coords(bus),Math.max(map.current.getZoom(),13));
  else if(points.length)map.current.fitBounds(L.latLngBounds(points.map(coords)),{padding:[55,55],maxZoom:13});
  else if(!selected){const all=locations.filter(p=>p.latitude!==null&&p.longitude!==null);if(all.length)map.current.fitBounds(L.latLngBounds(all.map(coords)),{padding:[45,45],maxZoom:14})}
 });return()=>{disposed=true}},[route,selected,ready,onStopSelect,navigation,locations]);
 return <><div ref={host} className="h-[420px] md:h-[540px] rounded-xl border border-border z-0" aria-label="Live bus and route stop map" role="region"/>{tileError&&<p className="muted text-sm mt-2" role="status">Map tiles are unavailable. Bus GPS and stop details are still shown below.</p>}</>;
}

export function LiveTracking({profile,workspace,onWorkspace}:{profile:Profile;workspace:string;onWorkspace:(code:string)=>void}){
 const code=profile.code==='platform'?workspace:profile.code;
 const canRead=profile.permissions.includes('tracking.read')&&profile.permissions.includes('fleet.read')&&(profile.code!=='platform'||profile.permissions.includes('clients.read'));
 const [draft,setDraft]=useState(code),[companies,setCompanies]=useState<Company[]>([]),[devices,setDevices]=useState<Device[]>([]),[locations,setLocations]=useState<Position[]>([]),[routes,setRoutes]=useState<ActiveRoute[]>([]),[mapStops,setMapStops]=useState<Stop[]>([]);
 const [selected,setSelected]=useState<string|null>(null),[selectedStop,setSelectedStop]=useState<Stop|null>(null),[follow,setFollow]=useState(false),[view3d,setView3d]=useState(false),[satellite,setSatellite]=useState(false),[error,setError]=useState(''),[loading,setLoading]=useState(false);
 const [navigation,setNavigation]=useState<RoadNavigation|null>(null);
 const selectBus=useCallback((id:string)=>{setSelected(id);setSelectedStop(null)},[]);
 const busy=useRef(false),requestEpoch=useRef(0);
 useEffect(()=>{setDraft(code)},[code]);
 useEffect(()=>{if(profile.code==='platform')void api<Company[]>('/clients?limit=100').then(setCompanies).catch(()=>{})},[profile.code]);
 useEffect(()=>{requestEpoch.current++;busy.current=false;setDevices([]);setLocations([]);setRoutes([]);setMapStops([]);setSelected(null);setSelectedStop(null);setNavigation(null);setError('');setLoading(false)},[code,canRead]);
 useEffect(()=>{if(!code||!canRead)return;let cancelled=false;const extra='?workspace='+encodeURIComponent(code);
  async function loadStops(){const all:Stop[]=[];for(let offset=0;;offset+=500){const batch=await api<Stop[]>('/fleet/map-stops'+extra+`&limit=500&offset=${offset}`);all.push(...batch);if(batch.length<500)break}if(!cancelled)setMapStops(all)}
  void loadStops().catch(e=>{if(!cancelled)setError((e as Error).message)});return()=>{cancelled=true}
 },[code,canRead]);
 async function inventory(extra:string){const all:Device[]=[];for(let offset=0;;offset+=100){const batch=await api<Device[]>('/fleet/devices'+extra+`&limit=100&offset=${offset}`);all.push(...batch);if(batch.length<100)return all}}
 async function refresh(){if(!code||!canRead||busy.current)return;const epoch=requestEpoch.current;busy.current=true;setLoading(true);setError('');
  try{const extra='?workspace='+encodeURIComponent(code);
   const [items,positions,activeRoutes]=await Promise.all([inventory(extra),api<Position[]>('/fleet/locations'+extra),api<ActiveRoute[]>('/fleet/live-routes'+extra)]);
   if(epoch===requestEpoch.current){setDevices(items);setLocations(positions);setRoutes(activeRoutes);setSelected(old=>old&&items.some(d=>d.id===old)?old:null)}
  }catch(e){if(epoch===requestEpoch.current)setError((e as Error).message)}
  finally{if(epoch===requestEpoch.current){busy.current=false;setLoading(false)}}}
 useEffect(()=>{void refresh();const timer=setInterval(()=>{if(!document.hidden)void refresh()},5000);return()=>clearInterval(timer)},[code,canRead]);
 useEffect(()=>{if(!code||!canRead)return;let stopped=false;let socket:WebSocket|null=null;let retry:ReturnType<typeof setTimeout>|null=null;
  function connect(){const protocol=window.location.protocol==='https:'?'wss:':'ws:';socket=new WebSocket(`${protocol}//${window.location.host}/api/ws/tracking?workspace=${encodeURIComponent(code)}`);
   socket.onmessage=event=>{if(stopped)return;try{const message=JSON.parse(event.data);if(message.type==='snapshot')setLocations(message.locations as Position[]);if(message.type==='location'){const location=message.location as Position;setLocations(old=>[...old.filter(p=>p.device_id!==location.device_id),location])}}catch{/* Keep the last valid map. */}};
   socket.onclose=()=>{if(!stopped)retry=setTimeout(connect,5000)};
  }connect();return()=>{stopped=true;if(retry)clearTimeout(retry);socket?.close()}
 },[code,canRead]);
 const mapped=locations.filter(p=>p.latitude!==null&&p.longitude!==null),live=mapped.filter(p=>fresh(p.recorded_at));
 const route=routes.find(r=>r.device_id===selected),position=locations.find(p=>p.device_id===selected);
 const destination=selectedStop||((position&&position.latitude!==null&&position.longitude!==null&&route?.stops.length)?[...route.stops].sort((a,b)=>Math.hypot(a.latitude-Number(position.latitude),a.longitude-Number(position.longitude))-Math.hypot(b.latitude-Number(position.latitude),b.longitude-Number(position.longitude)))[0]:undefined);
 useEffect(()=>{if(!code||!selected||!position||position.latitude===null||position.longitude===null||!destination||!fresh(position.recorded_at)){setNavigation(null);return}
  let cancelled=false;const query=navigationQuery({latitude:Number(position.latitude),longitude:Number(position.longitude)},destination);
  void api<RoadNavigation>('/fleet/navigation?workspace='+encodeURIComponent(code)+'&'+query).then(result=>{if(!cancelled)setNavigation(result)}).catch(()=>{if(!cancelled)setNavigation({available:false,reason:'Road routing is temporarily unavailable'})});
  return()=>{cancelled=true};
 },[code,selected,position?.latitude,position?.longitude,position?.recorded_at,destination?.id]);
 return <section aria-label="Live tracking">
 {profile.code==='platform'&&<form className="card p-5 mb-6 flex flex-wrap gap-4 items-end" onSubmit={(e:FormEvent)=>{e.preventDefault();onWorkspace(draft.trim().toLowerCase())}}><label className="flex-1 min-w-48">Company workspace<input list="tracking-companies" value={draft} onChange={e=>setDraft(e.target.value)} required placeholder="Select or enter company code"/><datalist id="tracking-companies">{companies.filter(c=>c.status==='active').map(c=><option key={c.code} value={c.code}>{c.name}</option>)}</datalist></label><Button>Open company</Button></form>}
 <div className="card p-6"><div className="flex flex-wrap items-center justify-between gap-3"><div><h2>Live fleet map</h2><p className="muted text-sm mt-2">Choose a bus to see its live position and ordered route stops. Positions refresh every 5 seconds.</p></div>{canRead&&code&&<Button variant="outline" disabled={loading} onClick={refresh}><RefreshCw size={16}/>{loading?' Loading…':' Refresh'}</Button>}</div>
 {!canRead&&<p className="muted mt-4">Your role does not include tracking access.</p>}{canRead&&!code&&<p className="muted mt-4">Select a company to view its buses.</p>}{error&&<p className="error" role="alert">{error}</p>}
 {canRead&&code&&<><div className="flex flex-wrap gap-3 my-5"><span className="pill"><Radio size={14}/>{live.length} live GPS</span><span className="pill neutral">{mapped.length-live.length} last known</span><span className="pill neutral">{devices.length} devices</span><span className="pill neutral"><MapPin size={14}/>{mapStops.length} stops on map</span></div>
 <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
  <div className="rounded-xl border border-border p-3 max-h-[540px] overflow-auto">
   <button type="button" onClick={()=>{setSelected(null);setFollow(false)}} aria-pressed={selected===null} className={`w-full rounded-lg p-3 text-left flex items-center gap-2 ${selected===null?'bg-info-soft text-info font-semibold':'hover:bg-muted'}`}><Navigation size={17}/> All buses</button>
   {devices.filter(d=>d.bus_registration).map(d=>{const p=locations.find(row=>row.device_id===d.id);const active=fresh(p?.recorded_at||null);return <button key={d.id} type="button" onClick={()=>{selectBus(d.id);setFollow(true)}} aria-pressed={selected===d.id} className={`w-full rounded-lg p-3 text-left flex gap-2 mt-1 ${selected===d.id?'bg-info-soft text-info':'hover:bg-muted'}`}><BusFront size={18} className="shrink-0 mt-0.5"/><span className="min-w-0"><strong className="block truncate">{d.bus_registration}</strong><span className="text-xs">{active?'● Live':p?.recorded_at?'● Last known':'○ No GPS'} · {d.name}</span></span></button>})}
   {!loading&&!devices.some(d=>d.bus_registration)&&<p className="muted text-sm p-3">No buses with assigned devices.</p>}
  </div>
  <div className="min-w-0"><div className="flex justify-end gap-2 mb-2">{satelliteTileUrl&&<Button type="button" variant="outline" aria-pressed={satellite} onClick={()=>setSatellite(value=>!value)}>{satellite?'Street map':'Satellite'}</Button>}<Button type="button" variant="outline" onClick={()=>setView3d(value=>!value)}>{view3d?'2D map':'3D follow view'}</Button></div>{view3d?<TrackingMap3D street={{url:tileUrl,attribution:tileAttribution}} satellite={satellite} locations={locations} selected={selected} onSelect={selectBus} follow={follow} stops={route?.stops||mapStops} onStopSelect={setSelectedStop} navigation={navigation}/>:<TrackingMap satellite={satellite} locations={locations} route={route} selected={selected} onSelect={selectBus} follow={follow} stops={mapStops} onStopSelect={setSelectedStop} navigation={navigation}/>}
   <p className="muted text-xs mt-2">Gray pins are company stops; numbered blue pins show the assigned route. Choose a bus and stop to see its road route. The 3D camera follows its GPS position; road data and GPS accuracy can differ.</p>
  </div>
 </div>
 {selected&&<div className="mt-5 rounded-xl border border-border p-4">
  <div className="flex flex-wrap items-start justify-between gap-3"><div><h3 className="font-semibold flex items-center gap-2"><BusFront size={18}/>{devices.find(d=>d.id===selected)?.bus_registration||'Selected bus'}</h3><p className="muted text-sm">{route?`${route.route_name} · ${route.direction==='auto'?'Direction pending':route.direction.toUpperCase()} · ${route.stops.length} stops`:'Assign a route to this bus to show its stops'}</p></div>
  <div className="flex gap-2 flex-wrap">{position?.latitude!==null&&position?.latitude!==undefined&&position?.longitude!==null&&<Button asChild variant="outline"><a href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(position.latitude+','+position.longitude)}`} target="_blank" rel="noopener noreferrer">Open location ↗</a></Button>}{position?.latitude!==null&&position?.latitude!==undefined&&position?.longitude!==null&&destination&&<Button asChild><a href={`https://www.google.com/maps/dir/?api=1&origin=${encodeURIComponent(position.latitude+','+position.longitude)}&destination=${encodeURIComponent(destination.latitude+','+destination.longitude)}&travelmode=driving`} target="_blank" rel="noopener noreferrer">Directions to {destination.name} ↗</a></Button>}<Button variant="outline" onClick={()=>setFollow(v=>!v)}>{follow?'Following bus':'Follow bus'}</Button></div></div>
  <p className="text-sm mt-3">{position?.recorded_at?`${fresh(position.recorded_at)?'Live':'Last known'} · ${new Date(position.recorded_at).toLocaleString()} · ${position.speed_mps===null?'Speed unavailable':Math.round(Number(position.speed_mps)*3.6)+' km/h'}`:'No GPS position yet'}</p>
  {destination&&<div className="mt-3 rounded-xl bg-info-soft p-4 text-sm text-foreground"><strong>{selectedStop?'Selected stop':'Nearest assigned stop'}: {destination.name}</strong><p className="mt-1">{navigation?.available?`${(Number(navigation.distance_m)/1000).toFixed(1)} km by road · ETA ${Math.max(1,Math.round(Number(navigation.duration_s)/60))} min · ${nextInstruction(navigation)}`:navigation?.reason||'Waiting for fresh GPS and road route…'}</p>{navigation?.available&&Number(navigation.snap_distance_m)>100&&<p className="mt-1 text-warn">GPS is {navigation.snap_distance_m} m from the mapped road. Check location accuracy.</p>}</div>}
  {!!route?.stops.length&&<div className="flex gap-2 overflow-x-auto py-3 mt-2">{route.stops.map(s=><button type="button" key={s.id} onClick={()=>setSelectedStop(s)} className={`shrink-0 rounded-full border px-3 py-1 text-sm flex items-center gap-1 ${destination?.id===s.id?'border-info bg-info-soft text-info':'hover:bg-muted'}`}><MapPin size={13}/>{s.sequence}. {s.name}</button>)}</div>}
 </div>}
 <div className="table-wrap mt-5"><table><thead><tr><th>DEVICE</th><th>BUS</th><th>GPS STATUS</th><th>LAST POSITION</th><th>SPEED</th><th>CONNECTION</th></tr></thead><tbody>{devices.map(d=>{const p=locations.find(row=>row.device_id===d.id);return <tr key={d.id} onClick={()=>selectBus(d.id)} className="cursor-pointer"><td>{d.name}</td><td>{d.bus_registration||'—'}</td><td>{d.connection_status==='online'&&d.gps_enabled===false?'No recent GPS fix':p?.recorded_at?(fresh(p.recorded_at)?'Live':'Stale'):'No GPS yet'}</td><td>{p?.recorded_at?new Date(p.recorded_at).toLocaleString():'—'}</td><td>{p?.speed_mps===null||p?.speed_mps===undefined?'—':`${Math.round(Number(p.speed_mps)*3.6)} km/h`}</td><td>{d.connection_status}</td></tr>})}</tbody></table>{!loading&&devices.length===0&&<p className="muted p-5">No devices in this company.</p>}</div></>}</div></section>;
}
