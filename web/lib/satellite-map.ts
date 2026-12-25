// Satellite pictures need a licence, so there is no default address.
export const satelliteTileUrl=process.env.NEXT_PUBLIC_SATELLITE_TILE_URL||'';
export const satelliteAttribution=process.env.NEXT_PUBLIC_SATELLITE_ATTRIBUTION||'';

export const satelliteStyle={
 version:8,
 // Many places have no imagery above zoom 18, so the last real tile is enlarged.
 sources:{imagery:{type:'raster',tiles:[satelliteTileUrl],tileSize:256,maxzoom:18,attribution:satelliteAttribution}},
 layers:[{id:'satellite-imagery',type:'raster',source:'imagery'}],
} as const;
