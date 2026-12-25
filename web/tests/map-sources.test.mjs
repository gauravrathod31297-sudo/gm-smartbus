import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readdirSync,readFileSync} from 'node:fs';

const root=new URL('../',import.meta.url);
const files=['app','components','lib'].flatMap(folder=>readdirSync(new URL(folder+'/',root),{recursive:true}).filter(name=>/\.(ts|tsx)$/.test(name)).map(name=>folder+'/'+name));

test('no map pictures from a provider that needs a licence',()=>{
 const found=files.filter(file=>/arcgisonline|mt\d?\.google|tiles\.maps\.eox/.test(readFileSync(new URL(file,root),'utf8')));
 assert.deepEqual(found,[]);
});

test('satellite pictures only come from the address in the settings',()=>{
 assert.match(readFileSync(new URL('lib/satellite-map.ts',root),'utf8'),/satelliteTileUrl=process\.env\.NEXT_PUBLIC_SATELLITE_TILE_URL\|\|''/);
});
