package com.gmsmartbus.console

import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import org.json.JSONArray
import org.maplibre.android.MapLibre
import org.maplibre.android.annotations.Marker
import org.maplibre.android.annotations.MarkerOptions
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style

private const val streetStyle="https://tiles.openfreemap.org/styles/liberty"
// Satellite pictures need a licence, so there is no default address. See android-console/README.md.
private val imageryStyle="""{"version":8,"sources":{"imagery":{"type":"raster","tiles":["${BuildConfig.SATELLITE_TILE_URL}"],"tileSize":256,"maxzoom":18,"attribution":"${BuildConfig.SATELLITE_ATTRIBUTION}"}},"layers":[{"id":"satellite-imagery","type":"raster","source":"imagery"}]}"""

private data class BusPoint(val id:String,val registration:String,val latitude:Double?,val longitude:Double?,val recorded:String)
private data class StopPoint(val sequence:Int,val name:String,val latitude:Double,val longitude:Double)
private class MapState(val view:MapView){var map:MapLibreMap?=null;val busMarkers=mutableMapOf<String,Marker>();val stopMarkers=mutableListOf<Marker>()}

@Composable internal fun NativeLivePanel(locations:JSONArray,routes:JSONArray){
 val buses=remember(locations){(0 until locations.length()).mapNotNull{locations.optJSONObject(it)}.map{
  BusPoint(it.optString("device_id"),it.optString("registration"),it.optDouble("latitude",Double.NaN).takeIf(Double::isFinite),it.optDouble("longitude",Double.NaN).takeIf(Double::isFinite),it.optString("recorded_at"))}}
 var selected by remember{mutableStateOf<String?>(null)}
 var satellite by remember{mutableStateOf(false)}
 var tilted by remember{mutableStateOf(false)}
 val chosen=selected?.let{id->buses.firstOrNull{it.id==id}}?:buses.firstOrNull()
 val route=(0 until routes.length()).mapNotNull{routes.optJSONObject(it)}.firstOrNull{it.optString("device_id")==chosen?.id}
 val stops=route?.optJSONArray("stops")?.let{array->(0 until array.length()).mapNotNull{array.optJSONObject(it)}.map{
  StopPoint(it.optInt("sequence"),it.optString("name"),it.optDouble("latitude"),it.optDouble("longitude"))}}?:emptyList()
 Column(Modifier.fillMaxSize().background(pale)){
  Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal=16.dp,vertical=12.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)){
   buses.forEach{bus->FilterChip(selected=chosen?.id==bus.id,onClick={selected=bus.id},label={Text(bus.registration.ifBlank{"Bus"})})}
  }
  Row(Modifier.fillMaxWidth().padding(horizontal=16.dp),horizontalArrangement=Arrangement.spacedBy(8.dp),verticalAlignment=Alignment.CenterVertically){
   if(BuildConfig.SATELLITE_TILE_URL.isNotBlank())FilterChip(selected=satellite,onClick={satellite=!satellite},label={Text(if(satellite)"Satellite" else "Street")})
   FilterChip(selected=tilted,onClick={tilted=!tilted},label={Text(if(tilted)"3D view" else "2D view")})
   Text("${buses.count{it.latitude!=null}} GPS",color=green,style=MaterialTheme.typography.labelMedium)
  }
  NativeFleetMap(buses,stops,chosen?.id,satellite,tilted,Modifier.fillMaxWidth().weight(1f).padding(16.dp))
  Card(Modifier.fillMaxWidth().padding(horizontal=16.dp,vertical=8.dp),shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=Color.White)){
   Column(Modifier.padding(16.dp)){
    Text(chosen?.registration?:"Choose a bus",style=MaterialTheme.typography.titleMedium,color=ink)
    Text(route?.optString("route_name")?.takeIf{it.isNotBlank()}?:"No assigned route",color=muted)
    Text(if(chosen?.latitude!=null)"Last GPS · ${chosen.recorded.take(19).replace('T',' ')}" else "Waiting for GPS",color=green,style=MaterialTheme.typography.bodySmall)
    if(stops.isNotEmpty())Text(stops.joinToString("  →  "){it.name},color=ink,style=MaterialTheme.typography.bodySmall)
   }
  }
 }
}

@Composable private fun NativeFleetMap(buses:List<BusPoint>,stops:List<StopPoint>,selected:String?,satellite:Boolean,tilted:Boolean,modifier:Modifier){
 val context=LocalContext.current
 val state=remember{MapLibre.getInstance(context);MapState(MapView(context).also{it.onCreate(null)})}
 var styleReady by remember{mutableStateOf(false)}
 DisposableEffect(state){state.view.onStart();state.view.onResume();onDispose{state.view.onPause();state.view.onStop();state.view.onDestroy()}}
 LaunchedEffect(satellite){styleReady=false;state.busMarkers.clear();state.stopMarkers.clear()
  state.view.getMapAsync{map->state.map=map
   map.setStyle(if(satellite)Style.Builder().fromJson(imageryStyle) else Style.Builder().fromUrl(streetStyle)){styleReady=true}
  }
 }
 val stopKey=stops.joinToString("|"){"${it.sequence}:${it.latitude}:${it.longitude}"}
 LaunchedEffect(styleReady,stopKey){if(!styleReady)return@LaunchedEffect
  val map=state.map?:return@LaunchedEffect
  state.stopMarkers.forEach(map::removeMarker);state.stopMarkers.clear()
  stops.forEach{stop->state.stopMarkers+=map.addMarker(MarkerOptions().position(LatLng(stop.latitude,stop.longitude)).title("${stop.sequence}. ${stop.name}"))}
 }
 val busKey=buses.joinToString("|"){"${it.id}:${it.latitude}:${it.longitude}"}
 LaunchedEffect(styleReady,busKey,selected,tilted){if(!styleReady)return@LaunchedEffect
  val map=state.map?:return@LaunchedEffect
  val valid=buses.filter{it.latitude!=null&&it.longitude!=null}
  val ids=valid.map{it.id}.toSet()
  state.busMarkers.keys.filter{it !in ids}.forEach{id->state.busMarkers.remove(id)?.let(map::removeMarker)}
  valid.forEach{bus->val point=LatLng(bus.latitude!!,bus.longitude!!);val marker=state.busMarkers[bus.id]
   if(marker==null)state.busMarkers[bus.id]=map.addMarker(MarkerOptions().position(point).title("🚌 ${bus.registration}"))
   else if(marker.position!=point){marker.position=point;map.updateMarker(marker)}
  }
  val target=valid.firstOrNull{it.id==selected}?.let{LatLng(it.latitude!!,it.longitude!!)}
   ?:stops.firstOrNull()?.let{LatLng(it.latitude,it.longitude)}
  if(target!=null)map.cameraPosition=CameraPosition.Builder().target(target).zoom(if(valid.isNotEmpty())15.0 else 12.0).tilt(if(tilted)55.0 else 0.0).build()
 }
 Surface(modifier,shape=RoundedCornerShape(20.dp),shadowElevation=3.dp){AndroidView(factory={state.view})}
}
