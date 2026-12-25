import type {Stop} from './iphone-journey';

const cacheName='gm-smartbus-announcements-v1';

export async function clearCachedAudio(){await caches.delete(cacheName)}

async function sha256(data:ArrayBuffer){
 const bytes=new Uint8Array(await crypto.subtle.digest('SHA-256',data));
 return Array.from(bytes,byte=>byte.toString(16).padStart(2,'0')).join('');
}

export async function cacheStopAudio(stops:Stop[],token:string){
 const storage=await caches.open(cacheName);
 let downloaded=0,missing=0;
 const seen=new Set<string>();
 for(const stop of stops)for(const asset of Object.values(stop.audio||{})){
  if(seen.has(asset.sha256))continue;
  seen.add(asset.sha256);
  if(!asset.url.startsWith('/api/device/audio/')||!asset.sha256.match(/^[0-9a-f]{64}$/)){missing++;continue}
  const existing=await storage.match(asset.url);
  if(existing&&await sha256(await existing.arrayBuffer())===asset.sha256)continue;
  const response=await fetch(asset.url,{headers:{Authorization:'Bearer '+token},cache:'no-store'});
  if(!response.ok){missing++;continue}
  const bytes=await response.arrayBuffer();
  if(bytes.byteLength>5_000_000||await sha256(bytes)!==asset.sha256){missing++;continue}
  await storage.put(asset.url,new Response(bytes,{headers:{'Content-Type':'audio/wav'}}));
  downloaded++;
 }
 return {downloaded,missing};
}

export async function cachedAudioReady(stop:Stop,languages:string[]){
 if(!languages.length||languages.some(language=>!stop.audio?.[language]))return false;
 const storage=await caches.open(cacheName);
 for(const language of languages)if(!await storage.match(stop.audio![language].url))return false;
 return true;
}

export async function playCachedAudio(stop:Stop,languages:string[],context:AudioContext,onDone?:(played:boolean)=>void){
 if(!await cachedAudioReady(stop,languages))return false;
 try{
  await context.resume();
  const storage=await caches.open(cacheName);
  let start=context.currentTime+.03;
  for(const [index,language] of languages.entries()){
   const response=await storage.match(stop.audio![language].url);
   if(!response)throw Error('Cached announcement missing');
   const decoded=await context.decodeAudioData(await response.arrayBuffer());
   const source=context.createBufferSource();source.buffer=decoded;source.connect(context.destination);
   if(index===languages.length-1)source.onended=()=>onDone?.(true);
   source.start(start);start+=decoded.duration+.2;
  }
  return true;
 }catch{onDone?.(false);return false}
}
