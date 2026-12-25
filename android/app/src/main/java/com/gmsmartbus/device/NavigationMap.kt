package com.gmsmartbus.device

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color as AndroidColor
import android.graphics.Paint
import android.graphics.Path
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import org.json.JSONObject
import org.maplibre.android.MapLibre
import org.maplibre.android.annotations.IconFactory
import org.maplibre.android.annotations.Marker
import org.maplibre.android.annotations.MarkerOptions
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.Style
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.PropertyFactory.lineColor
import org.maplibre.android.style.layers.PropertyFactory.lineWidth
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.LineString
import org.maplibre.geojson.Point
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin

private const val mapStyle="https://tiles.openfreemap.org/styles/liberty"
// Satellite pictures need a licence, so there is no default address. See android/README.md.
val satelliteAvailable=BuildConfig.SATELLITE_TILE_URL.isNotBlank()
private val satelliteStyle="""{"version":8,"sources":{"imagery":{"type":"raster","tiles":["${BuildConfig.SATELLITE_TILE_URL}"],"tileSize":256,"maxzoom":18,"attribution":"${BuildConfig.SATELLITE_ATTRIBUTION}"}},"layers":[{"id":"satellite-imagery","type":"raster","source":"imagery"}]}"""

private fun busIcon():Bitmap{
 val bitmap=Bitmap.createBitmap(96,96,Bitmap.Config.ARGB_8888)
 val canvas=Canvas(bitmap)
 val paint=Paint(Paint.ANTI_ALIAS_FLAG)
 paint.color=AndroidColor.WHITE;canvas.drawCircle(48f,48f,44f,paint)
 paint.color=AndroidColor.rgb(8,126,108);canvas.drawCircle(48f,48f,36f,paint)
 paint.color=AndroidColor.WHITE
 val arrow=Path().apply{moveTo(48f,22f);lineTo(68f,66f);lineTo(48f,57f);lineTo(28f,66f);close()}
 canvas.drawPath(arrow,paint)
 return bitmap
}

private fun roadBearing(points:List<Point>):Double{
 if(points.size<2)return 0.0
 val first=points[0];val second=points[1]
 val a=Math.toRadians(first.latitude());val b=Math.toRadians(second.latitude())
 val delta=Math.toRadians(second.longitude()-first.longitude())
 val y=sin(delta)*cos(b)
 val x=cos(a)*sin(b)-sin(a)*cos(b)*cos(delta)
 return (Math.toDegrees(atan2(y,x))+360.0)%360.0
}

private class MapObjects(val mapView:MapView){
 var map:MapLibreMap?=null
 val stopMarkers=mutableListOf<Marker>()
 var busMarker:Marker?=null
 var lastCamera:LatLng?=null
 var wasFollowing=false
}

@Composable
fun NavigationMap(latitude:Double?,longitude:Double?,stops:List<CachedStop>,road:JSONObject?,
 nextStop:CachedStop?=null,follow:Boolean=true,tilted:Boolean=false,satellite:Boolean=false,modifier:Modifier=Modifier.fillMaxWidth().height(300.dp)){
 val context=LocalContext.current
 val busIcon=remember{IconFactory.getInstance(context).fromBitmap(busIcon())}
 val objects=remember{MapLibre.getInstance(context);MapObjects(MapView(context).also{it.onCreate(null)})}
 var styleReady by remember{mutableStateOf(false)}
 DisposableEffect(objects){objects.mapView.onStart();objects.mapView.onResume();onDispose{
  objects.mapView.onPause();objects.mapView.onStop();objects.mapView.onDestroy()
 }}
 LaunchedEffect(objects,satellite){styleReady=false;objects.stopMarkers.clear();objects.busMarker=null;objects.lastCamera=null
  objects.mapView.getMapAsync{map->objects.map=map;map.setStyle(if(satellite)Style.Builder().fromJson(satelliteStyle) else Style.Builder().fromUrl(mapStyle)){style->
  style.addSource(GeoJsonSource("bus-road",Feature.fromGeometry(LineString.fromLngLats(emptyList<Point>()))))
  style.addLayer(LineLayer("bus-road-outline","bus-road").withProperties(lineColor("#ffffff"),lineWidth(10f)))
  style.addLayer(LineLayer("bus-road-line","bus-road").withProperties(lineColor("#2563eb"),lineWidth(6f)))
  styleReady=true
 }}}
 // Route refreshes must not clear the whole map or its bus marker.
 val stopSignature=stops.joinToString("|"){"${it.id}:${it.name}:${it.latitude}:${it.longitude}"}
 LaunchedEffect(styleReady,stopSignature,nextStop?.id){if(!styleReady)return@LaunchedEffect
  val map=objects.map?:return@LaunchedEffect
  objects.stopMarkers.forEach(map::removeMarker);objects.stopMarkers.clear()
  for(stop in stops)objects.stopMarkers+=map.addMarker(MarkerOptions()
   .position(LatLng(stop.latitude,stop.longitude))
   .title("${if(stop.id==nextStop?.id)"NEXT · " else ""}${stop.sequence}. ${stop.name}"))
 }
 val geometry=road?.takeIf{it.optBoolean("available")}?.optJSONArray("geometry")?.toString()
 val points=remember(geometry){val result=mutableListOf<Point>();val line=road?.optJSONArray("geometry")
  if(line!=null)for(index in 0 until line.length()){val pair=line.optJSONArray(index)?:continue
   if(pair.length()>=2)result+=Point.fromLngLat(pair.optDouble(0),pair.optDouble(1))};result}
 LaunchedEffect(styleReady,geometry){if(styleReady)objects.map?.style?.getSourceAs<GeoJsonSource>("bus-road")
  ?.setGeoJson(Feature.fromGeometry(LineString.fromLngLats(points)))}
 LaunchedEffect(styleReady,latitude,longitude,follow,tilted,geometry){if(!styleReady)return@LaunchedEffect
  val map=objects.map?:return@LaunchedEffect
  if(latitude!=null&&longitude!=null){
   val position=LatLng(latitude,longitude)
   val marker=objects.busMarker
   if(marker==null)objects.busMarker=map.addMarker(MarkerOptions().position(position).icon(busIcon).title("Bus · live GPS"))
   else if(distanceMeters(marker.position.latitude,marker.position.longitude,latitude,longitude)>3.0){
    marker.position=position;map.updateMarker(marker)
   }
   if(follow){
    val moved=objects.lastCamera?.let{distanceMeters(it.latitude,it.longitude,latitude,longitude)}?:Double.POSITIVE_INFINITY
    if(moved>8.0||!objects.wasFollowing||map.cameraPosition.tilt!=(if(tilted)45.0 else 0.0)){
     val camera=CameraPosition.Builder().target(position).zoom(if(tilted)16.5 else 15.5)
      .tilt(if(tilted)45.0 else 0.0).bearing(if(tilted)roadBearing(points) else 0.0).build()
     map.easeCamera(CameraUpdateFactory.newCameraPosition(camera),750)
     objects.lastCamera=position
    }
   }
   objects.wasFollowing=follow
  }else if(stops.isNotEmpty()&&follow&&objects.lastCamera==null){
   val start=LatLng(stops[0].latitude,stops[0].longitude)
   map.cameraPosition=CameraPosition.Builder().target(start).zoom(13.0).tilt(0.0).build()
   objects.lastCamera=start
  }
 }
 AndroidView(factory={objects.mapView},modifier=modifier)
}
