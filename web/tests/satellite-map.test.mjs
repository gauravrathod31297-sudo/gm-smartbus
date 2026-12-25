import {test} from 'node:test';
import assert from 'node:assert/strict';
import {parseBounds,satelliteLayer,satelliteStyle} from '../lib/satellite-map.ts';

const street={url:'https://{s}.example.com/{z}/{x}/{y}.png',attribution:'street credit'};
const settings={url:'/satellite/{z}/{x}/{y}.webp',attribution:'picture credit',maxZoom:14,bounds:[69.97,22.51,71.07,24.41]};

test('bounds are west, south, east, north; anything else means no limit',()=>{
 assert.deepEqual(parseBounds('69.97, 22.51,71.07,24.41'),[69.97,22.51,71.07,24.41]);
 for(const wrong of ['',undefined,'1,2,3','a,b,c,d','71,22,69,24','69,24,71,22'])assert.equal(parseBounds(wrong),undefined);
});

test('the flat map asks for pictures only where there are some',()=>{
 const layer=satelliteLayer(settings);
 assert.equal(layer.maxNativeZoom,14);assert.equal(layer.maxZoom,22);
 assert.deepEqual(layer.bounds,[[22.51,69.97],[24.41,71.07]]);
 assert.equal(satelliteLayer({...settings,bounds:undefined}).bounds,undefined);
});

test('the 3D map has full addresses and keeps the street map under the pictures',()=>{
 const style=satelliteStyle('https://bus.example.com',street,settings);
 assert.deepEqual(style.sources.imagery.tiles,['https://bus.example.com/satellite/{z}/{x}/{y}.webp']);
 assert.deepEqual(style.sources.street.tiles,['https://a.example.com/{z}/{x}/{y}.png']);
 assert.deepEqual(style.layers.map(layer=>layer.source),['street','imagery']);
 assert.deepEqual(style.sources.imagery.bounds,settings.bounds);assert.equal(style.sources.imagery.maxzoom,14);
 assert.equal(satelliteStyle('https://bus.example.com',street,{...settings,url:'https://pictures.example.com/{z}/{x}/{y}'}).sources.imagery.tiles[0],'https://pictures.example.com/{z}/{x}/{y}');
});
