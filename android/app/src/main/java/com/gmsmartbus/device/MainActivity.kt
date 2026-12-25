package com.gmsmartbus.device

import android.Manifest
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.UUID
import java.time.Instant
import kotlin.math.*

private val forest=Color(0xFF073B31)
private val mint=Color(0xFFB9F3D0)
private val paper=Color(0xFFF4F6F8)
private val ink=Color(0xFF14252B)
private val muted=Color(0xFF64767D)
private val teal=Color(0xFF087E6C)
private data class RouteInfo(val id:String,val name:String,val code:String,val versionId:String)
internal class DeviceAuthException(message:String):Exception(message)

class DeviceApi(private val credentials:CredentialStore){
 private fun request(path:String,body:JSONObject?=null,authenticated:Boolean=true,method:String?=null):String{
  val connection=URL(BuildConfig.API_BASE_URL.trimEnd('/')+"/"+path).openConnection() as HttpURLConnection
  try{
   connection.connectTimeout=10000;connection.readTimeout=15000
   connection.requestMethod=method?:if(body==null)"GET" else "POST"
   connection.setRequestProperty("Accept","application/json")
   connection.setRequestProperty("User-Agent","GM-SmartBus-Android/${BuildConfig.VERSION_NAME}")
   if(authenticated)connection.setRequestProperty("Authorization","Bearer ${credentials.load() ?: error("Activate device first")}")
   if(body!=null){connection.setRequestProperty("Content-Type","application/json");connection.doOutput=true;connection.outputStream.use{it.write(body.toString().toByteArray())}}
   val responseCode=connection.responseCode
   val text=(if(responseCode in 200..299)connection.inputStream else connection.errorStream)?.bufferedReader()?.use{it.readText()}?:"{}"
   if(responseCode !in 200..299){
    val message=runCatching{JSONObject(text).optString("detail","Request failed")}.getOrDefault("Request failed")
    if(responseCode==401&&authenticated)throw DeviceAuthException(message)
    error(message)
   }
   return text
  }finally{connection.disconnect()}
 }
 fun get(path:String)=JSONObject(request(path))
 fun list(path:String)=JSONArray(request(path))
 fun post(path:String,body:JSONObject,authenticated:Boolean=true)=JSONObject(request(path,body,authenticated))
 fun put(path:String,body:JSONObject)=JSONObject(request(path,body,method="PUT"))
}

suspend fun syncPendingTrips(store:Store,api:DeviceApi){
 for(trip in store.pendingTrips()){
  val body=JSONObject().put("id",trip.id).put("route_id",trip.routeId).put("route_version_id",trip.routeVersion)
   .put("direction",trip.direction).put("started_at",Instant.ofEpochMilli(trip.startedAt).toString())
  trip.endedAt?.let{body.put("ended_at",Instant.ofEpochMilli(it).toString())}
  api.put("device/trips/${trip.id}",body)
  store.tripSynced(trip.id,trip.endedAt)
 }
}

private suspend fun syncRoutePlans(context:Context,store:Store,api:DeviceApi):Pair<String,List<RouteInfo>>{
 val identity=api.get("device/me")
 val raw=api.list("device/routes")
 val candidates=api.list("device/route-candidates")
 context.getSharedPreferences("journey",0).edit().putString("route_candidates",candidates.toString()).apply()
 val found=(0 until raw.length()).map{raw.getJSONObject(it)}.map{
  RouteInfo(it.getString("id"),it.getString("name"),it.getString("code"),it.getString("version_id"))
 }
 val credential=CredentialStore(context).load()?:error("Activate device first")
 var cachedPlans=0
 var lastFailure=""
 for(route in found.take(12))try{
  val manifest=api.get("device/routes/${route.id}")
  val version=manifest.getString("version_id")
  val cached=mutableListOf<CachedStop>()
  for(direction in listOf("up","down")){
   val stops=manifest.optJSONArray(direction)?:continue
   for(index in 0 until stops.length()){
    val stop=stops.getJSONObject(index)
    cached+=CachedStop("$version:$direction:${stop.getString("id")}",version,direction,
     stop.getInt("sequence"),stop.getString("name"),stop.optString("name_hi"),stop.optString("name_mr"),
     stop.optString("name_gu"),stop.getDouble("latitude"),stop.getDouble("longitude"),stop.optJSONObject("audio")?.toString())
   }
  }
  if(cached.none{it.direction=="up"})error("${route.name} has no stops. Add stops in the company dashboard.")
  runCatching{AnnouncementAudio.cacheManifest(context,manifest,credential)}
  store.replaceStops(version,cached)
  cachedPlans++
  manifest.optJSONArray("announcement_languages")?.let{
   context.getSharedPreferences("announcements",0).edit().putString("languages",it.toString()).apply()
  }
 }catch(error:Exception){lastFailure=error.message?:"Route download failed"}
 if(found.isNotEmpty()&&cachedPlans==0)error("Stops did not sync: $lastFailure")
 return identity.optString("registration","Assigned bus") to found
}

internal suspend fun refreshAssignedRoutePlans(context:Context,store:Store,api:DeviceApi){syncRoutePlans(context,store,api)}

class MainActivity:ComponentActivity(){override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState);setContent{
 MaterialTheme(colorScheme=lightColorScheme(primary=forest,secondary=teal,background=paper,surface=Color.White)){DeviceScreen()}
}}}

@OptIn(ExperimentalMaterial3Api::class)
@Composable fun DeviceScreen(){
 val context=LocalContext.current;val scope=rememberCoroutineScope();val app=context.applicationContext as SmartBusApp
 val credentials=remember{CredentialStore(context)};val api=remember{DeviceApi(credentials)}
 var activated by remember{mutableStateOf(credentials.load()!=null)}
 var workspace by remember{mutableStateOf("")};var deviceId by remember{mutableStateOf("")};var activationCode by remember{mutableStateOf("")}
 var pairingOtp by remember{mutableStateOf("")};var showManualPair by remember{mutableStateOf(false)}
 var status by remember{mutableStateOf(if(activated)"Ready for route sync" else "Activation required")}
 var busy by remember{mutableStateOf(false)};var bus by remember{mutableStateOf("Bus not connected")}
 var deactivationPassword by remember{mutableStateOf("")}
 var languageChoices by remember{mutableStateOf(AnnouncementControls.languages(context))}
 var routes by remember{mutableStateOf<List<RouteInfo>>(emptyList())}
 var updateStatus by remember{mutableStateOf("Checking for updates…")}
 var updateUrl by remember{mutableStateOf("")}
 var updateVersion by remember{mutableStateOf("")}
 var updateAction by remember{mutableStateOf("update")}
 var roadNavigation by remember{mutableStateOf<JSONObject?>(null)}
 var showNavigation by remember{mutableStateOf(false)}
 var satelliteMap by remember{mutableStateOf(false)}
 var showSettings by remember{mutableStateOf(false)}
 var direction by remember{mutableStateOf(context.getSharedPreferences("journey",0).getString("next_direction","up")?:"up")};var trip by remember{mutableStateOf<ActiveTrip?>(null)}
 suspend fun returnToPairing(){
  credentials.clear()
  context.stopService(Intent(context,TrackingService::class.java))
  AnnouncementControls.cancel(context)
  withContext(Dispatchers.IO){app.db.store().activeOnce()?.let{app.db.store().trip(it.copy(endedAt=System.currentTimeMillis()))}}
  activated=false;trip=null;routes=emptyList();bus="Bus not connected";showSettings=false;showNavigation=false
  status="Device access revoked. Ask your admin for a new 8-digit pairing OTP."
 }
 val version=trip?.routeVersion?.takeIf{it.isNotBlank()}?:routes.firstOrNull()?.versionId.orEmpty()
 val displayDirection=if(trip?.direction=="up"||trip?.direction=="down")direction else "up"
 val stopsFlow=remember(version,displayDirection){app.db.store().stops(version,displayDirection)}
 val stops by stopsFlow.collectAsState(initial=emptyList())
 LaunchedEffect(version,direction){if(version.isNotBlank()&&direction=="down"){
  val store=app.db.store()
  if(store.stopsOnce(version,"down").isEmpty()){
   val outward=store.stopsOnce(version,"up")
   if(outward.size>=2)store.cache(outward.asReversed().mapIndexed{index,stop->
    stop.copy(id="$version:down:${stop.id.substringAfterLast(':')}",direction="down",sequence=index+1)
   })
  }
 }}
 val gpsFlow=remember{app.db.store().latestGps()};val latestGps by gpsFlow.collectAsState(initial=null)
 val pendingFlow=remember{app.db.store().pendingCount()};val pendingGps by pendingFlow.collectAsState(initial=0)
 val gps=latestGps?.takeIf{it.tripId==trip?.id}
 var clockMs by remember{mutableLongStateOf(System.currentTimeMillis())}
 LaunchedEffect(trip?.id){while(true){clockMs=System.currentTimeMillis();delay(5000)}}
 // A fix can arrive between two UI clock ticks. Clamp that tiny negative age
 // instead of alternating LIVE/STALE on every location callback.
 val gpsAgeMs=gps?.let{(System.currentTimeMillis()-it.recordedAt).coerceAtLeast(0L)}
 val gpsFresh=gps!=null&&gpsAgeMs!=null&&gpsAgeMs<=90000L&&gps.accuracy<=100f
 val journeyNext=if(trip?.direction=="up"||trip?.direction=="down")stops.firstOrNull{it.sequence>(trip?.currentStop?:0)} else null
 val currentNavFix by rememberUpdatedState(gps)
 val currentNavFresh by rememberUpdatedState(gpsFresh)
 LaunchedEffect(journeyNext?.id,activated){
  roadNavigation=null
  val target=journeyNext?:return@LaunchedEffect
  while(activated){
   val fix=currentNavFix
   if(currentNavFresh&&fix!=null)
    roadNavigation=withContext(Dispatchers.IO){runCatching{api.get("device/navigation?origin_lat=${fix.latitude}&origin_lon=${fix.longitude}&stop_lat=${target.latitude}&stop_lon=${target.longitude}")}.getOrNull()}
   delay(8000)
  }
 }
 val tripFlow=remember{app.db.store().active()};val observedTrip by tripFlow.collectAsState(initial=null)
 LaunchedEffect(observedTrip){val current=observedTrip;trip=current;if(current?.direction=="up"||current?.direction=="down")direction=current.direction}
 LaunchedEffect(observedTrip?.id,activated){if(observedTrip!=null&&activated){
  val fine=ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_FINE_LOCATION)==android.content.pm.PackageManager.PERMISSION_GRANTED
  val coarse=ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_COARSE_LOCATION)==android.content.pm.PackageManager.PERMISSION_GRANTED
  if(fine||coarse)runCatching{ContextCompat.startForegroundService(context,Intent(context,TrackingService::class.java))}.onFailure{status="Tracking could not resume: ${it.message?:"check location settings"}"}
  else status="Location permission is required to resume this trip"
 }}
 LaunchedEffect(activated){if(activated)withContext(Dispatchers.IO){runCatching{syncPendingTrips(app.db.store(),api)}}}
 LaunchedEffect(activated){while(activated){
  if(credentials.load()==null){returnToPairing();break}
  try{withContext(Dispatchers.IO){api.get("device/me")}}
  catch(error:DeviceAuthException){returnToPairing();break}
  catch(_:Exception){} // Temporary network loss must not unpair an offline bus.
  delay(30000)
 }}
 LaunchedEffect(activated){while(activated){withContext(Dispatchers.IO){runCatching{AnnouncementControls.syncOnce(context)}};languageChoices=AnnouncementControls.languages(context);delay(15000)}}
 suspend fun checkForUpdate(){
  updateStatus="Checking for updates…"
  try{val release=withContext(Dispatchers.IO){api.get("device/release/android")}
   val published=release.optString("version")
   val link=release.optString("url")
   val action=release.optString("action","update")
   val installable=if(action=="rollback")release.optInt("build_code",0)>BuildConfig.VERSION_CODE else isNewerRelease(BuildConfig.VERSION_NAME,published)
   if(installable&&link.startsWith("https://")){
    updateAction=action;updateVersion=published;updateUrl=link;updateStatus=if(action=="rollback")"Rollback available · $published" else "Update available · $published"
   }else{updateVersion="";updateUrl="";updateStatus="Up to date · ${BuildConfig.VERSION_NAME}"}
  }catch(error:Exception){updateStatus="Update check unavailable · ${error.message?:"try again later"}"}
 }
 LaunchedEffect(activated){if(activated)while(true){checkForUpdate();delay(6*60*60*1000L)}}
 val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){result->
  val granted=result[Manifest.permission.ACCESS_FINE_LOCATION]==true||result[Manifest.permission.ACCESS_COARSE_LOCATION]==true
  if(granted){scope.launch{if(withContext(Dispatchers.IO){app.db.store().activeOnce()}==null&&routes.isNotEmpty())
   withContext(Dispatchers.IO){app.db.store().trip(ActiveTrip(UUID.randomUUID().toString(),"","auto",System.currentTimeMillis()))}
   ContextCompat.startForegroundService(context,Intent(context,TrackingService::class.java));status="Automatic GPS tracking active"}}
  else{scope.launch{trip?.let{withContext(Dispatchers.IO){app.db.store().trip(it.copy(endedAt=System.currentTimeMillis()))}};trip=null};status="Location permission is required"}
 }
 LaunchedEffect(activated){if(activated){
  try{val pair=withContext(Dispatchers.IO){syncRoutePlans(context,app.db.store(),api)}
   bus=pair.first;routes=pair.second
   if(routes.isNotEmpty()){
    if(withContext(Dispatchers.IO){app.db.store().activeOnce()}==null)
     withContext(Dispatchers.IO){app.db.store().trip(ActiveTrip(UUID.randomUUID().toString(),"","auto",System.currentTimeMillis()))}
    val fine=ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_FINE_LOCATION)==android.content.pm.PackageManager.PERMISSION_GRANTED
    val coarse=ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_COARSE_LOCATION)==android.content.pm.PackageManager.PERMISSION_GRANTED
    if(fine||coarse)ContextCompat.startForegroundService(context,Intent(context,TrackingService::class.java))
    else{val permissions=mutableListOf(Manifest.permission.ACCESS_FINE_LOCATION,Manifest.permission.ACCESS_COARSE_LOCATION)
     if(Build.VERSION.SDK_INT>=33)permissions+=Manifest.permission.POST_NOTIFICATIONS
     permission.launch(permissions.toTypedArray())}
    status="Automatic GPS tracking ready"
   }else status="Assign a route to this bus, then tap Sync routes"
  }catch(error:Exception){
   if(error is DeviceAuthException)returnToPairing()
   else status=error.message?:"Route sync unavailable. Tap Sync routes to retry"
  }
 }}
 suspend fun activateDevice(pairWorkspace:String,pairDeviceId:String,pairCode:String){
  busy=true
  try{
   val token=withContext(Dispatchers.IO){api.post("device/activate",JSONObject().put("workspace",pairWorkspace).put("device_id",pairDeviceId).put("activation_code",pairCode).put("platform","android"),false).getString("access_token")}
   credentials.save(token);AnnouncementControls.schedule(context);activated=true;status="Device activated"
   pairingOtp="";activationCode=""
  }catch(error:Exception){status=error.message?:"Activation failed"}finally{busy=false}
 }
 suspend fun activateWithOtp(){
  busy=true
  try{
   val token=withContext(Dispatchers.IO){api.post("device/activate-otp",JSONObject().put("otp",pairingOtp),false).getString("access_token")}
   credentials.save(token);AnnouncementControls.schedule(context);activated=true;status="Device activated";pairingOtp=""
  }catch(error:Exception){status=error.message?:"Pairing OTP failed"}finally{busy=false}
 }
 Surface(modifier=Modifier.fillMaxSize(),color=paper){Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(horizontal=18.dp,vertical=16.dp),verticalArrangement=Arrangement.spacedBy(18.dp)){
  BoxWithConstraints(Modifier.fillMaxWidth()){
   val compact=maxWidth<360.dp
   Row(Modifier.fillMaxWidth(),verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){
    Column(Modifier.weight(1f)){
     Text("GM / SMARTBUS",style=if(compact)MaterialTheme.typography.labelMedium else MaterialTheme.typography.labelLarge,color=teal,fontWeight=FontWeight.ExtraBold,maxLines=1)
     Spacer(Modifier.height(5.dp))
     Text(if(compact)"Driver" else "Driver console",style=if(compact)MaterialTheme.typography.titleLarge else MaterialTheme.typography.headlineMedium,
      color=ink,fontWeight=FontWeight.Bold,maxLines=1,overflow=TextOverflow.Ellipsis)
    }
    StatusPill(if(trip!=null)"LIVE" else if(activated)"READY" else "SETUP",compact)
    IconButton(onClick={showSettings=true}){Text("⋮",style=MaterialTheme.typography.headlineMedium,color=forest)}
   }
  }
  Card(colors=CardDefaults.cardColors(containerColor=forest),shape=RoundedCornerShape(28.dp),elevation=CardDefaults.cardElevation(defaultElevation=7.dp)){
   Column(Modifier.fillMaxWidth().background(Brush.linearGradient(listOf(forest,Color(0xFF0A6A59)))).padding(24.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
    Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){Text(if(trip!=null)"JOURNEY IN PROGRESS" else "DEVICE STATUS",color=mint,style=MaterialTheme.typography.labelMedium,fontWeight=FontWeight.Bold);Text("●",color=mint)}
    Text(bus,color=Color.White,style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
    Text(status,color=Color(0xFFE0F5EA),style=MaterialTheme.typography.bodyLarge)
    if(activated)Button(onClick={showNavigation=true},enabled=stops.isNotEmpty(),
     colors=ButtonDefaults.buttonColors(containerColor=Color.White,contentColor=forest),modifier=Modifier.fillMaxWidth()){
     Text("Navigate to next stop  ↗",fontWeight=FontWeight.Bold)
    }
    HorizontalDivider(color=Color.White.copy(alpha=.20f))
    Text(if(trip!=null)"Location is saved offline and synced when connected." else if(activated)"Route sync and GPS tracking start automatically when the app opens." else "Activate once using the code from your company admin.",color=Color(0xFFD8EFE5),style=MaterialTheme.typography.bodySmall)
   }
  }
  if(!activated){Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(24.dp),elevation=CardDefaults.cardElevation(defaultElevation=2.dp)){Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
   StepLabel("01", "DEVICE SETUP")
   Text("Activate this device",style=MaterialTheme.typography.titleLarge,color=ink,fontWeight=FontWeight.Bold)
   Text("In Devices, choose this bus device and generate a fresh pairing OTP. Enter only its eight digits here.",style=MaterialTheme.typography.bodyMedium,color=muted)
   OutlinedTextField(pairingOtp,{pairingOtp=it.filter(Char::isDigit).take(8)},label={Text("8-digit pairing OTP")},placeholder={Text("12345678")},modifier=Modifier.fillMaxWidth(),singleLine=true,keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.NumberPassword))
   Button(onClick={scope.launch{activateWithOtp()}},enabled=!busy&&pairingOtp.length==8,modifier=Modifier.fillMaxWidth().height(54.dp),shape=RoundedCornerShape(14.dp)){Text(if(busy)"Pairing…" else "Pair this device  →",fontWeight=FontWeight.Bold)}
   TextButton(onClick={showManualPair=!showManualPair}){Text(if(showManualPair)"Hide manual entry" else "Use workspace and device ID instead")}
   if(showManualPair){
    OutlinedTextField(workspace,{workspace=it.lowercase()},label={Text("Company workspace")},modifier=Modifier.fillMaxWidth(),singleLine=true)
    OutlinedTextField(deviceId,{deviceId=it},label={Text("Device ID")},modifier=Modifier.fillMaxWidth(),singleLine=true)
    OutlinedTextField(activationCode,{activationCode=it.uppercase()},label={Text("One-time activation code")},modifier=Modifier.fillMaxWidth(),singleLine=true)
    Button(onClick={scope.launch{activateDevice(workspace.trim(),deviceId.trim(),activationCode.trim())}},enabled=!busy&&workspace.isNotBlank()&&deviceId.isNotBlank()&&activationCode.isNotBlank(),modifier=Modifier.fillMaxWidth().height(54.dp),shape=RoundedCornerShape(14.dp)){Text(if(busy)"Activating…" else "Activate device  →",fontWeight=FontWeight.Bold)}
   }
  }}}
  else{
   Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(24.dp),elevation=CardDefaults.cardElevation(defaultElevation=2.dp)){Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
    StepLabel("03", "LIVE JOURNEY")
    Text("Journey progress",style=MaterialTheme.typography.titleLarge,color=ink,fontWeight=FontWeight.Bold)
    val directionKnown=trip?.direction=="up"||trip?.direction=="down"
    val current=if(directionKnown)stops.lastOrNull{it.sequence<=(trip?.currentStop?:0)} else null
    val next=if(directionKnown)stops.firstOrNull{it.sequence>(trip?.currentStop?:0)} else null
    Text(current?.name?:if(stops.isEmpty())"Route not synced" else if(directionKnown)"Trip start" else "Detecting route from GPS",style=MaterialTheme.typography.headlineSmall,color=ink,fontWeight=FontWeight.Bold)
    Text("NEXT STOP",color=teal,style=MaterialTheme.typography.labelSmall,fontWeight=FontWeight.Bold)
    Text(next?.name?:if(stops.isEmpty())"Sync stops first" else if(directionKnown)"Route complete" else "GPS will select direction",style=MaterialTheme.typography.titleMedium,color=ink,fontWeight=FontWeight.SemiBold)
    Text("${stops.size} stops available offline",color=muted,style=MaterialTheme.typography.bodySmall)
    if(trip!=null)Text(if(gpsFresh)"GPS live · ±${gps?.accuracy?.roundToInt()?:0} m · ${(gpsAgeMs?:0L)/1000}s ago" else if(gps==null)"Waiting for first GPS fix. Check Location permission and device location." else if(gpsAgeMs!=null&&gpsAgeMs<=90000L)"GPS weak · accuracy ±${gps.accuracy.roundToInt()} m. Waiting for a precise fix." else "GPS stale · last fix ${(gpsAgeMs?:0L)/1000}s ago. Check location settings.",color=if(gpsFresh)teal else Color(0xFF9C342E),style=MaterialTheme.typography.bodySmall)
    if(trip!=null)Text(if(pendingGps==0)"GPS uploads up to date" else "$pendingGps GPS points saved offline · waiting to upload",color=if(pendingGps==0)teal else Color(0xFF9C342E),style=MaterialTheme.typography.bodySmall)
    if(gpsFresh&&next!=null){val fix=gps!!;val distance=distanceMeters(fix.latitude,fix.longitude,next.latitude,next.longitude);val road=roadNavigation?.takeIf{it.optBoolean("available")};val eta=if(fix.speed>1)"~${max(1,(distance/fix.speed/60).roundToInt())} min" else "waiting";Text("Speed: ${max(0,(fix.speed*3.6).roundToInt())} km/h",style=MaterialTheme.typography.bodySmall);Text(if(road!=null)"Road distance: ${"%.1f".format(road.optDouble("distance_m")/1000)} km · ETA ${max(1,(road.optDouble("duration_s")/60).roundToInt())} min" else "Direct distance: ${max(0,distance.roundToInt())} m · ETA $eta (approximate)",style=MaterialTheme.typography.bodySmall);road?.optJSONArray("steps")?.let{steps->for(index in 0 until steps.length()){val step=steps.optJSONObject(index)?:continue;if(step.optDouble("distance_m")>15&&step.optString("type")!="depart"&&step.optString("type")!="arrive"){Text("${step.optString("modifier").replaceFirstChar{it.uppercase()}} · ${step.optString("road")}",color=teal,style=MaterialTheme.typography.bodyMedium,fontWeight=FontWeight.Bold);break}}}}
    if(!showNavigation){
     if(satelliteAvailable)TextButton(onClick={satelliteMap=!satelliteMap}){Text(if(satelliteMap)"Street map" else "Satellite map")}
     NavigationMap(if(gpsFresh)gps?.latitude else null,if(gpsFresh)gps?.longitude else null,stops,roadNavigation,next,satellite=satelliteMap)
    }
    if(stops.isNotEmpty()){
     Text(if(directionKnown)"STOPS · ${displayDirection.uppercase()}" else "ROUTE STOPS · SERIAL ORDER",color=teal,style=MaterialTheme.typography.labelSmall,fontWeight=FontWeight.Bold)
     stops.forEach{stop->Text("${stop.sequence.toString().padStart(2,'0')}   ${stop.name}",style=MaterialTheme.typography.bodyMedium,color=if(stop.id==next?.id)teal else ink,fontWeight=if(stop.id==next?.id)FontWeight.Bold else FontWeight.Normal)}
    }
    Text("Offline announcements use the company's selected languages. Check installed voices before departure.",style=MaterialTheme.typography.bodySmall,color=muted)
   }}
   if(updateUrl.isNotBlank())AlertDialog(onDismissRequest={updateUrl=""},title={Text(if(updateAction=="rollback")"GM SmartBus rollback available" else "GM SmartBus update available")},text={Text(if(updateAction=="rollback")"A previous stable build is offered as version $updateVersion. Install the signed replacement APK to roll back app behavior. Your pairing and saved data are retained." else "Version $updateVersion is ready. Download it and confirm installation on this Android device. Your pairing and saved route data are retained when the same signed app is updated.")},confirmButton={TextButton(onClick={context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(updateUrl)).addCategory(Intent.CATEGORY_BROWSABLE))}){Text(if(updateAction=="rollback")"Install rollback" else "Update app")}},dismissButton={TextButton(onClick={updateUrl=""}){Text("Later")}})
  }
  Text("GM SmartBus  ·  Android test device",modifier=Modifier.fillMaxWidth(),textAlign=TextAlign.Center,style=MaterialTheme.typography.labelSmall,color=muted)
 }}
 if(showSettings)ModalBottomSheet(onDismissRequest={showSettings=false},containerColor=paper){
  Column(Modifier.fillMaxWidth().heightIn(max=620.dp).verticalScroll(rememberScrollState()).padding(horizontal=18.dp),
   verticalArrangement=Arrangement.spacedBy(14.dp)){
   Text("Device settings",style=MaterialTheme.typography.headlineSmall,color=ink,fontWeight=FontWeight.Bold)
   Text("Route, sound, updates and access",style=MaterialTheme.typography.bodyMedium,color=muted)
   if(activated){
   Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(24.dp),elevation=CardDefaults.cardElevation(defaultElevation=2.dp)){Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
    StepLabel("02", "ROUTE SETUP")
    Text("Route for this journey",style=MaterialTheme.typography.titleLarge,color=ink,fontWeight=FontWeight.Bold)
    Text("Keep the route available even when the network drops.",style=MaterialTheme.typography.bodyMedium,color=muted)
    Button(onClick={scope.launch{busy=true;try{val pair=withContext(Dispatchers.IO){syncRoutePlans(context,app.db.store(),api)};bus=pair.first;routes=pair.second;status=if(routes.isEmpty())"No assigned route yet" else "Route synced · GPS selects direction automatically";if(routes.isNotEmpty()&&withContext(Dispatchers.IO){app.db.store().activeOnce()}==null){withContext(Dispatchers.IO){app.db.store().trip(ActiveTrip(UUID.randomUUID().toString(),"","auto",System.currentTimeMillis()))};val permissions=mutableListOf(Manifest.permission.ACCESS_FINE_LOCATION,Manifest.permission.ACCESS_COARSE_LOCATION);if(Build.VERSION.SDK_INT>=33)permissions+=Manifest.permission.POST_NOTIFICATIONS;permission.launch(permissions.toTypedArray())}}catch(error:Exception){if(error is DeviceAuthException)returnToPairing() else status=error.message?:"Route sync failed"}finally{busy=false}}},enabled=!busy){Text(if(busy)"Syncing…" else "Sync assigned route")}
    if(routes.isNotEmpty())Text("${routes.size} route plan ready. Drive along the road; GPS chooses the direction and next stop.",style=MaterialTheme.typography.bodySmall,color=muted)
    if(Build.VERSION.SDK_INT>=29&&ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_BACKGROUND_LOCATION)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
     Text("For tracking after a reboot, allow location all the time in Android settings. Keep battery usage unrestricted for this bus device.",style=MaterialTheme.typography.bodySmall,color=Color(0xFF9C342E))
     OutlinedButton(onClick={context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:${context.packageName}")))}){Text("Open background location settings")}
    }
   }}
   Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(24.dp)){Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(9.dp)){
    Text("App updates",style=MaterialTheme.typography.titleMedium,color=ink,fontWeight=FontWeight.Bold)
    Text(updateStatus,color=if(updateUrl.isNotBlank())teal else muted,style=MaterialTheme.typography.bodySmall)
    OutlinedButton(onClick={scope.launch{checkForUpdate()}},enabled=!busy){Text("Check now")}
   }}
   Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(24.dp),elevation=CardDefaults.cardElevation(defaultElevation=2.dp)){Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text("Announcement languages",style=MaterialTheme.typography.titleMedium,color=ink,fontWeight=FontWeight.Bold)
    Text("Choose one or more voices for offline use. Company dashboard changes sync when online.",style=MaterialTheme.typography.bodySmall,color=muted)
    listOf("en" to "English","hi" to "Hindi","mr" to "Marathi","gu" to "Gujarati").forEach{(code,label)->
     Row(verticalAlignment=androidx.compose.ui.Alignment.CenterVertically){Checkbox(checked=code in languageChoices,onCheckedChange={enabled->
      val next=if(enabled)languageChoices+code else languageChoices.filter{it!=code}
      if(next.isNotEmpty()){languageChoices=next;AnnouncementControls.saveLanguages(context,next)}
     });Text(label)}
    }
    OutlinedButton(onClick={scope.launch{busy=true;try{val failure=withContext(Dispatchers.IO){AnnouncementControls.playTest(context,languageChoices)};status=failure?:"Announcement playback completed"}finally{busy=false}}},enabled=!busy){Text("Test announcement on this phone")}
   }}
   Text("Trips start when GPS identifies the assigned route. Terminal trips end automatically after a three-minute dwell; mid-route stops retain progress.",style=MaterialTheme.typography.bodySmall,color=muted)
   OutlinedTextField(deactivationPassword,{deactivationPassword=it},label={Text("Admin device deactivation password")},modifier=Modifier.fillMaxWidth(),singleLine=true,visualTransformation=androidx.compose.ui.text.input.PasswordVisualTransformation())
   TextButton(onClick={scope.launch{busy=true;try{withContext(Dispatchers.IO){api.post("device/deactivate",JSONObject().put("password",deactivationPassword))};context.stopService(Intent(context,TrackingService::class.java));trip?.let{withContext(Dispatchers.IO){app.db.store().trip(it.copy(endedAt=System.currentTimeMillis()))}};credentials.clear();AnnouncementControls.cancel(context);activated=false;trip=null;routes=emptyList();deactivationPassword="";status="Activation required"}catch(error:Exception){status=error.message?:"Deactivation denied"}finally{busy=false}}},enabled=!busy&&deactivationPassword.isNotBlank()){Text("Remove device access")}
   }else Text("Activate the device to manage these settings.",color=muted)
   Spacer(Modifier.height(24.dp))
  }
 }
 if(showNavigation)DriverNavigationDialog(if(gpsFresh)gps?.latitude else null,if(gpsFresh)gps?.longitude else null,
  gps?.speed,gpsFresh,stops,journeyNext,roadNavigation,bus,trip?.direction?:"auto",satelliteMap,{satelliteMap=it},onDismiss={showNavigation=false})
}
@Composable private fun StatusPill(text:String,compact:Boolean=false){Box(Modifier.border(1.dp,Color(0xFFB9DED0),RoundedCornerShape(40.dp)).background(Color(0xFFE6F5EE),RoundedCornerShape(40.dp)).padding(horizontal=if(compact)8.dp else 13.dp,vertical=8.dp)){Text(text,color=forest,style=MaterialTheme.typography.labelSmall,fontWeight=FontWeight.ExtraBold,maxLines=1)}}
@Composable private fun StepLabel(number:String,label:String){Row(horizontalArrangement=Arrangement.spacedBy(9.dp)){Box(Modifier.background(Color(0xFFE3F4EC),RoundedCornerShape(8.dp)).padding(horizontal=9.dp,vertical=5.dp)){Text(number,color=teal,style=MaterialTheme.typography.labelSmall,fontWeight=FontWeight.Bold)};Text(label,color=teal,style=MaterialTheme.typography.labelMedium,fontWeight=FontWeight.Bold)}}
