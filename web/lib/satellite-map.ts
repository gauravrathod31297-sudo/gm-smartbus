// Satellite pictures need a licence, so there is no default address. See infra/satellite/README.md.
export const satelliteTileUrl=process.env.NEXT_PUBLIC_SATELLITE_TILE_URL||'';
export const satelliteAttribution=process.env.NEXT_PUBLIC_SATELLITE_ATTRIBUTION||'';

type Bounds=[number,number,number,number];
type Satellite={url:string;attribution:string;maxZoom:number;bounds?:Bounds};

/** "west,south,east,north" in degrees. Outside of it no picture is asked for. */
export function parseBounds(text:string|undefined):Bounds|undefined{
 const parts=(text||'').split(',').map(part=>part.trim()?Number(part):NaN);
 if(parts.length!==4||!parts.every(Number.isFinite)||parts[0]>=parts[2]||parts[1]>=parts[3])return undefined;
 return parts as Bounds;
}

// Above maxZoom the last real picture is enlarged.
const settings:Satellite={url:satelliteTileUrl,attribution:satelliteAttribution,maxZoom:Number(process.env.NEXT_PUBLIC_SATELLITE_MAX_ZOOM)||18,bounds:parseBounds(process.env.NEXT_PUBLIC_SATELLITE_BOUNDS)};

export function satelliteLayer({attribution,maxZoom,bounds}:Satellite=settings){
 return {attribution,maxNativeZoom:maxZoom,maxZoom:22,zIndex:2,
  bounds:bounds&&[[bounds[1],bounds[0]],[bounds[3],bounds[2]]] as [[number,number],[number,number]]};
}

/** The 3D map cannot use an address without a host. The street map stays below, for places without a picture. */
export function satelliteStyle(origin:string,street:{url:string;attribution:string},{url,attribution,maxZoom,bounds}:Satellite=settings){
 return {
  version:8,
  sources:{
   street:{type:'raster',tiles:[street.url.replace('{s}','a')],tileSize:256,maxzoom:19,attribution:street.attribution},
   imagery:{type:'raster',tiles:[url.startsWith('/')?origin+url:url],tileSize:256,maxzoom:maxZoom,attribution,...(bounds&&{bounds})},
  },
  layers:[{id:'street-map',type:'raster',source:'street'},{id:'satellite-imagery',type:'raster',source:'imagery'}],
 };
}
