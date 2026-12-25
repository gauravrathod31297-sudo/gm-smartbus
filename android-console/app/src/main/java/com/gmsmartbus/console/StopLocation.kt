package com.gmsmartbus.console

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.ui.window.Dialog
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import org.maplibre.android.MapLibre
import org.maplibre.android.annotations.Marker
import org.maplibre.android.annotations.MarkerOptions
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import kotlin.coroutines.resume

internal suspend fun currentStopLocation(context:Context):Location{
 val manager=context.getSystemService(Context.LOCATION_SERVICE) as LocationManager
 val fine=context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED
 val coarse=context.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED
 if(!fine&&!coarse)throw IllegalStateException("Allow location permission to use My location")
 val providers=listOfNotNull(LocationManager.GPS_PROVIDER.takeIf{fine&&manager.isProviderEnabled(it)},
  LocationManager.NETWORK_PROVIDER.takeIf{manager.isProviderEnabled(it)})
 if(providers.isEmpty())throw IllegalStateException("Turn on Location in Android settings")
 val recent=providers.mapNotNull{runCatching{manager.getLastKnownLocation(it)}.getOrNull()}
  .filter{System.currentTimeMillis()-it.time<120_000}.minByOrNull{it.accuracy}
 if(recent!=null&&recent.accuracy<=50f)return recent
 val fresh=withTimeoutOrNull(20_000){suspendCancellableCoroutine<Location>{continuation->
  val listener=object:LocationListener{override fun onLocationChanged(location:Location){
   if(continuation.isActive){manager.removeUpdates(this);continuation.resume(location)}
  }}
  continuation.invokeOnCancellation{manager.removeUpdates(listener)}
  try{providers.forEach{manager.requestLocationUpdates(it,0L,0f,listener,Looper.getMainLooper())}}
  catch(e:Exception){manager.removeUpdates(listener);continuation.cancel(e)}
 }}
 return fresh?:recent?:throw IllegalStateException("No GPS fix yet. Move outdoors and retry, or choose a point on the map")
}

private class PinMapState(val view:MapView){var map:MapLibreMap?=null;var marker:Marker?=null}

@Composable internal fun StopPinDialog(latitude:Double?,longitude:Double?,onClose:()->Unit,onPick:(Double,Double)->Unit){
 val context=LocalContext.current
 val state=remember{MapLibre.getInstance(context);PinMapState(MapView(context).also{it.onCreate(null)})}
 var point by remember{mutableStateOf(if(latitude!=null&&longitude!=null)LatLng(latitude,longitude) else null)}
 var ready by remember{mutableStateOf(false)}
 DisposableEffect(state){state.view.onStart();state.view.onResume();onDispose{state.view.onPause();state.view.onStop();state.view.onDestroy()}}
 LaunchedEffect(state){state.view.getMapAsync{map->state.map=map
  map.setStyle(Style.Builder().fromUrl("https://tiles.openfreemap.org/styles/liberty")){
   ready=true
   map.addOnMapClickListener{tapped->point=tapped;true}
  }
 }}
 LaunchedEffect(ready,point){if(ready){val map=state.map?:return@LaunchedEffect
  state.marker?.let(map::removeMarker);state.marker=point?.let{map.addMarker(MarkerOptions().position(it).title("Selected stop"))}
  map.cameraPosition=CameraPosition.Builder().target(point?:LatLng(20.5937,78.9629)).zoom(if(point==null)4.5 else 16.0).build()
 }}
 Dialog(onDismissRequest=onClose){Surface(shape=RoundedCornerShape(24.dp),color=androidx.compose.ui.graphics.Color.White){
  Column(Modifier.fillMaxWidth().padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
   Text("Choose stop on map",style=MaterialTheme.typography.titleLarge)
   Text("Move the map and tap the exact stop position.",style=MaterialTheme.typography.bodySmall,color=muted)
   Surface(Modifier.fillMaxWidth().height(390.dp),shape=RoundedCornerShape(16.dp)){
    AndroidView(factory={state.view})
   }
   Text(point?.let{"${"%.7f".format(java.util.Locale.US,it.latitude)}, ${"%.7f".format(java.util.Locale.US,it.longitude)}"}?:"Tap a point to place a pin",color=muted)
   Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End,verticalAlignment=Alignment.CenterVertically){
    TextButton(onClick=onClose){Text("Cancel")}
    Button(enabled=point!=null,onClick={point?.let{onPick(it.latitude,it.longitude)};onClose()}){Text("Use this point")}
   }
  }
 }}
}
