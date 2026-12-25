import type {Map as MapLibreMap} from 'maplibre-gl';

export function addBuildings(map:MapLibreMap){
 if(map.getStyle().layers.some(layer=>layer.type==='fill-extrusion')||map.getLayer('smartbus-buildings'))return;
 if(!map.getSource('openfreemap'))map.addSource('openfreemap',{type:'vector',url:'https://tiles.openfreemap.org/planet'});
 const firstLabel=map.getStyle().layers.find(layer=>layer.type==='symbol')?.id;
 map.addLayer({id:'smartbus-buildings',source:'openfreemap','source-layer':'building',type:'fill-extrusion',minzoom:15,
  filter:['!=',['get','hide_3d'],true],paint:{'fill-extrusion-color':'#cbd5e1',
   'fill-extrusion-height':['coalesce',['get','render_height'],15],
   'fill-extrusion-base':['coalesce',['get','render_min_height'],0],
   'fill-extrusion-opacity':.7}},firstLabel);
}
