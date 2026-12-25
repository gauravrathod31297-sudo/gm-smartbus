import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {cacheStopAudio,cachedAudioReady,clearCachedAudio} from '../lib/device-audio.ts';

test('downloaded stop audio is cached only after its SHA-256 matches',async()=>{
 const entries=new Map();
 globalThis.caches={
  open:async()=>({match:async url=>entries.get(url)?.clone(),put:async(url,response)=>entries.set(url,response.clone())}),
  delete:async()=>{entries.clear();return true}
 };
 const data=new TextEncoder().encode('sample wav bytes');
 const sha256=createHash('sha256').update(data).digest('hex');
 const url='/api/device/audio/route/stop/gu';
 const stop={audio:{gu:{url,sha256,duration_seconds:2,content_type:'audio/wav'}}};
 const originalFetch=globalThis.fetch;
 try{
  globalThis.fetch=async()=>new Response(data);
  assert.deepEqual(await cacheStopAudio([stop],'device-token'),{downloaded:1,missing:0});
  assert.equal(await cachedAudioReady(stop,['gu']),true);
  await clearCachedAudio();
  globalThis.fetch=async()=>new Response(new TextEncoder().encode('tampered'));
  assert.deepEqual(await cacheStopAudio([stop],'device-token'),{downloaded:0,missing:1});
  assert.equal(await cachedAudioReady(stop,['gu']),false);
 }finally{globalThis.fetch=originalFetch;delete globalThis.caches}
});
