package com.gmsmartbus.device

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.os.Bundle
import android.os.SystemClock
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.speech.tts.TextToSpeech
import android.speech.tts.Voice
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import kotlinx.coroutines.Job
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.util.UUID
import java.util.Locale

class TrackingService:Service(),LocationListener{
 private val scope=CoroutineScope(Dispatchers.IO+SupervisorJob())
 private val mutex=Mutex()
 private val syncMutex=Mutex()
 private var trackingJob:Job?=null
 private var syncJob:Job?=null
 private var controlJob:Job?=null
 @Synchronized private fun requestSync(){if(syncJob?.isActive!=true)syncJob=scope.launch{syncPending()}}
 private lateinit var locationManager:LocationManager
 private lateinit var speech:TextToSpeech
 @Volatile private var speechReady=false
 @Volatile private var lastFixElapsedMs=0L
 @Volatile private var lastAcceptedLocation:Location?=null
 private var terminalSinceElapsedMs=0L
 private var reverseCandidate:String?=null
 private var reverseFirstAt=0L
 private var reverseLastAt=0L
 private var reverseFixes=0
 private var restartFirstAt=0L
 private var restartLastAt=0L
 private var restartFixes=0
 private val locales=mapOf("en" to Locale.ENGLISH,"hi" to Locale.Builder().setLanguage("hi").setRegion("IN").build(),"mr" to Locale.Builder().setLanguage("mr").setRegion("IN").build(),"gu" to Locale.Builder().setLanguage("gu").setRegion("IN").build())
 private fun languages():List<String>{val raw=getSharedPreferences("announcements",0).getString("languages","[\"en\",\"hi\",\"mr\",\"gu\"]")?:"[]";return runCatching{val a=JSONArray(raw);(0 until a.length()).map{a.getString(it)}.filter{locales.containsKey(it)}.distinct()}.getOrDefault(listOf("en","hi","mr","gu"))}
 private val store get()=(application as SmartBusApp).db.store()
 override fun onCreate(){super.onCreate()
  getSystemService(NotificationManager::class.java).createNotificationChannel(NotificationChannel("trip","Trip tracking",NotificationManager.IMPORTANCE_LOW))
  startForeground(51,NotificationCompat.Builder(this,"trip").setSmallIcon(android.R.drawable.ic_menu_mylocation)
   .setContentTitle("GM SmartBus trip active").setContentText("Location is being saved and synced").setOngoing(true).build())
  locationManager=getSystemService(LocationManager::class.java)
  speech=TextToSpeech(this){result->speechReady=result==TextToSpeech.SUCCESS}
 }
 override fun onStartCommand(intent:Intent?,flags:Int,startId:Int):Int{
  if(trackingJob?.isActive==true)return START_STICKY
  controlJob=scope.launch{var ticks=0;while(store.activeOnce()!=null){runCatching{AnnouncementControls.syncOnce(this@TrackingService)};if(ticks%4==0){
   if(store.activeOnce()?.direction=="auto")runCatching{refreshAssignedRoutePlans(this@TrackingService,store,DeviceApi(CredentialStore(this@TrackingService)))}
   else runCatching{refreshRouteAudio()}
  };if(ticks%960==0)runCatching{UpdateNotifier.check(this@TrackingService)};ticks++;delay(15000)}}
  trackingJob=scope.launch{if(store.activeOnce()==null){stopSelf();return@launch}
   val fine=ContextCompat.checkSelfPermission(this@TrackingService,Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED
   val coarse=ContextCompat.checkSelfPermission(this@TrackingService,Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED
   if(!fine&&!coarse){stopSelf();return@launch}
   val registered=withContext(Dispatchers.Main){
    var count=0
    if(fine&&locationManager.isProviderEnabled(LocationManager.GPS_PROVIDER)){
     if(runCatching{locationManager.requestLocationUpdates(LocationManager.GPS_PROVIDER,2000,0f,this@TrackingService)}.isSuccess)count++
    }
    if((fine||coarse)&&locationManager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)){
     if(runCatching{locationManager.requestLocationUpdates(LocationManager.NETWORK_PROVIDER,3000,0f,this@TrackingService)}.isSuccess)count++
    }
    count
   }
   if(registered==0){stopSelf();return@launch}
   while(store.activeOnce()!=null){
    val battery=runCatching{val manager=getSystemService(android.os.BatteryManager::class.java);manager.getIntProperty(android.os.BatteryManager.BATTERY_PROPERTY_CAPACITY).takeIf{it in 0..100}}.getOrNull()
    val gpsEnabled=lastFixElapsedMs>0&&SystemClock.elapsedRealtime()-lastFixElapsedMs<90000
    try{DeviceApi(CredentialStore(this@TrackingService)).post("device/heartbeat",JSONObject().put("battery_percent",battery).put("gps_enabled",gpsEnabled).put("app_version",BuildConfig.VERSION_NAME))}
    catch(error:DeviceAuthException){CredentialStore(this@TrackingService).clear();store.activeOnce()?.let{store.trip(it.copy(endedAt=System.currentTimeMillis()))};stopSelf();break}
    catch(_:Exception){} // Keep GPS available during a temporary network outage.
    requestSync()
    delay(30000)
   }
  }
  return START_STICKY
 }
 override fun onLocationChanged(location:Location){
  val ageMs=(SystemClock.elapsedRealtimeNanos()-location.elapsedRealtimeNanos)/1000000
  if(ageMs !in 0..30000||!location.hasAccuracy()||location.accuracy !in 0f..500f)return
  val previousLocation=lastAcceptedLocation
  if(location.provider==LocationManager.NETWORK_PROVIDER&&previousLocation?.provider==LocationManager.GPS_PROVIDER&&
   (location.elapsedRealtimeNanos-previousLocation.elapsedRealtimeNanos)/1000000<10000&&previousLocation.accuracy<=location.accuracy)return
  scope.launch{mutex.withLock{
  val active=store.activeOnce()?:return@withLock
  val previous=store.lastGpsForTrip(active.id)
  val event=GpsEvent(UUID.randomUUID().toString(),active.id,store.maxSeq()+1,location.latitude,location.longitude,
   location.accuracy,location.speed.coerceAtLeast(0f),System.currentTimeMillis())
  store.gps(event)
  lastAcceptedLocation=location
  lastFixElapsedMs=SystemClock.elapsedRealtime()
  val candidates=candidateRoutes()
  val routeMatch=matchJourney(previous,event,candidates)?:matchEndpointGeofence(previous,event,candidates)
  var journey=active
  var justMatched=false
  if(active.direction=="auto"&&routeMatch!=null){
   try{journey=resolveMatchedTrip(active,routeMatch);justMatched=true}catch(_:Exception){return@withLock}
  }else if(active.direction!="auto"&&active.routeId!=null&&routeMatch!=null&&
      routeMatch.routeId==active.routeId&&routeMatch.direction!=active.direction){
   val oldStops=store.stopsOnce(active.routeVersion,active.direction)
   val now=event.recordedAt
   if(reverseCandidate!=routeMatch.direction||now-reverseLastAt>30_000L){
    reverseCandidate=routeMatch.direction;reverseFirstAt=now;reverseFixes=1
   }else reverseFixes++
   reverseLastAt=now
   val confirmed=reverseFixes>=2&&now-reverseFirstAt>=2_000L
   if(oldStops.isNotEmpty()&&routeMatch.versionId==active.routeVersion&&
      (active.currentStop>=oldStops.last().sequence||confirmed)){
    val ended=active.copy(endedAt=System.currentTimeMillis())
    store.trip(ended)
    journey=ActiveTrip(UUID.randomUUID().toString(),active.routeVersion,routeMatch.direction,
     System.currentTimeMillis(),currentStop=routeMatch.completedSequence,
     announcedStop=routeMatch.completedSequence,routeId=active.routeId)
    store.trip(journey)
    requestSync()
    justMatched=true
    reverseCandidate=null;reverseFixes=0
   }
  }else if(active.direction!="auto"&&active.routeId!=null&&routeMatch!=null&&routeMatch.routeId==active.routeId&&routeMatch.direction==active.direction){
   reverseCandidate=null;reverseFixes=0
   val oldStops=store.stopsOnce(active.routeVersion,active.direction)
   val nearStart=oldStops.isNotEmpty()&&restartAtRouteStart(event,oldStops.first(),active.currentStop,routeMatch.completedSequence)
   val terminalRestart=oldStops.size>=2&&active.currentStop>=oldStops.last().sequence&&routeMatch.completedSequence<oldStops.last().sequence&&
      distanceMeters(event.latitude,event.longitude,oldStops.last().latitude,oldStops.last().longitude)>120.0
   if(nearStart||terminalRestart){
    if(event.recordedAt-restartLastAt>30_000L){restartFirstAt=event.recordedAt;restartFixes=1}
    else restartFixes++
    restartLastAt=event.recordedAt
   }else restartFixes=0
   if(routeMatch.versionId==active.routeVersion&&(nearStart||terminalRestart)&&restartFixes>=2&&event.recordedAt-restartFirstAt>=2_000L){
    store.trip(active.copy(endedAt=System.currentTimeMillis()))
    journey=ActiveTrip(UUID.randomUUID().toString(),active.routeVersion,active.direction,System.currentTimeMillis(),
     currentStop=routeMatch.completedSequence,announcedStop=routeMatch.completedSequence,routeId=active.routeId)
    store.trip(journey);requestSync();justMatched=true;restartFixes=0
   }
  }
  if(journey.direction=="auto")return@withLock
  val stops=store.stopsOnce(journey.routeVersion,journey.direction)
  val progress=recoveredStopSequence(previous,event,stops,journey.currentStop)
  if(progress>journey.currentStop)store.reachStop(journey.id,progress)
  val next=stops.firstOrNull{it.sequence>progress}
  val from=stops.lastOrNull{it.sequence<=progress}
  val visitPreferences=getSharedPreferences("stop-visits",0)
  val lastVisits=mutableMapOf<String,AnnouncementAttempt>()
  for(attempt in store.announcementsForTrip(journey.id))
   lastVisits.putIfAbsent(serverStopId(attempt.stopId),attempt)
  for(stop in stops){
   if(stop.sequence>progress)continue
   val stopId=serverStopId(stop.id)
   val previousVisit=lastVisits[stopId]?:continue
   val key="${journey.id}:$stopId"
   val distance=distanceMeters(event.latitude,event.longitude,stop.latitude,stop.longitude)
   if(event.accuracy<=25f&&distance<=25.0)
    visitPreferences.edit().putBoolean("$key:arrived",true).apply()
   // A lead-time announcement happens before arrival. It must not re-arm during
   // that same approach, even when the bus is slow in traffic.
   if(event.accuracy<=35f&&distance>=75.0&&
      (visitPreferences.getBoolean("$key:arrived",false)||event.recordedAt-previousVisit.occurredAt>=300_000L)){
    if(!visitPreferences.getBoolean(key,false))visitPreferences.edit().putBoolean(key,true).apply()
   }
  }
  val revisit=stops.filter{it.sequence<=progress}.filter{stop->
   val stopId=serverStopId(stop.id)
   val previousVisit=lastVisits[stopId]
   previousVisit!=null&&canRepeatStop(event,stop,previousVisit.occurredAt,
    visitPreferences.getBoolean("${journey.id}:$stopId",false))
  }.minByOrNull{distanceMeters(event.latitude,event.longitude,it.latitude,it.longitude)}
  // Older builds could mark a stop reached without ever queuing its voice.
  // Recover that one stop only when the current precise fix is inside its circle.
  val missed=missedReachedStop(event,stops,progress,journey.announcedStop)
  val target=missed?:revisit?:next
  val atStop=target!=null&&insideStopGeofence(event,target.latitude,target.longitude)
  var announcedNow=false
  if(target!=null&&(revisit!=null||target.sequence>journey.announcedStop)&&(atStop||
      (missed==null&&revisit==null&&shouldAnnounce(previous,event,from,target,AnnouncementAudio.leadSeconds(target,languages()))))&&
     (AnnouncementAudio.filesForStop(this@TrackingService,target,languages())!=null||canSpeakAnyLanguage())){
   val attemptId=UUID.randomUUID().toString()
   if(speakStop(journey.id,target){success->scope.launch{
     store.announcementStatus(attemptId,if(success)"played" else "failed")
     requestSync()
    }}){
    val claimed=if(revisit!=null)1 else if(missed!=null)store.claimReachedAnnouncement(journey.id,target.sequence)
     else store.claimAnnouncement(journey.id,target.sequence)
    if(claimed>0){
    if(revisit!=null){
     val key="${journey.id}:${serverStopId(target.id)}"
     visitPreferences.edit().putBoolean(key,false).putBoolean("$key:arrived",true).apply()
    }
    announcedNow=true
    val spoken=if(AnnouncementAudio.filesForStop(this@TrackingService,target,languages())!=null)languages() else languages().filter{offlineVoice(locales.getValue(it))!=null}
    val eta=(distanceMeters(event.latitude,event.longitude,target.latitude,target.longitude)/maxOf(1.2,event.speed.toDouble())).coerceIn(0.0,120.0)
    store.announcementAttempt(AnnouncementAttempt(attemptId,journey.id,serverStopId(target.id),JSONArray(spoken).toString(),eta,event.recordedAt,"queued"))
    }
   }
  }
  if(next!=null&&(journey.announcedStop>=next.sequence||announcedNow))
   reachedNextStop(progress,stops,location.latitude,location.longitude,location.accuracy)?.let{store.reachStop(journey.id,it)}
  val updated=store.activeOnce()
  val atTerminal=updated?.id==journey.id&&stops.size>=2&&updated.currentStop>=stops.last().sequence&&
   location.accuracy<=40f&&location.speed<1.5f
  if(atTerminal){
   val now=SystemClock.elapsedRealtime()
   if(terminalSinceElapsedMs==0L)terminalSinceElapsedMs=now
   else if(now-terminalSinceElapsedMs>=180000){
    store.trip(updated!!.copy(endedAt=System.currentTimeMillis()))
    store.trip(ActiveTrip(UUID.randomUUID().toString(),"","auto",System.currentTimeMillis()))
    terminalSinceElapsedMs=0L
   }
  }else terminalSinceElapsedMs=0L
 }
 requestSync()
 }
 }
 private fun candidateRoutes():List<MatchRoute>{
  val raw=getSharedPreferences("journey",0).getString("route_candidates","[]")?:"[]"
  return runCatching{
   val routes=JSONArray(raw)
   (0 until routes.length()).map{index->
    val route=routes.getJSONObject(index)
    fun stops(direction:String):List<MatchStop>{
     val points=route.optJSONArray(direction)?:JSONArray()
     return (0 until points.length()).map{position->
      val point=points.getJSONObject(position)
      MatchStop(point.getString("id"),point.getInt("sequence"),point.getDouble("latitude"),point.getDouble("longitude"))
     }
    }
    MatchRoute(route.getString("id"),route.getString("version_id"),stops("up"),stops("down"))
   }
  }.getOrDefault(emptyList())
 }
 private suspend fun resolveMatchedTrip(active:ActiveTrip,match:JourneyMatch):ActiveTrip{
  val preCached=store.stopsOnce(match.versionId,match.direction)
  if(preCached.size>=2&&preCached.any{it.id.endsWith(":${match.nextStopId}")}){
   if(store.resolveAutoTrip(active.id,match.routeId,match.versionId,match.direction,match.completedSequence)!=1)
    throw IllegalStateException("Trip changed during route detection")
   requestSync()
   return active.copy(routeVersion=match.versionId,routeId=match.routeId,direction=match.direction,
    currentStop=match.completedSequence,announcedStop=match.completedSequence)
  }
  val manifest=runCatching{DeviceApi(CredentialStore(this)).get("device/routes/${match.routeId}")}.getOrNull()
  if(manifest==null){
   val cached=store.stopsOnce(match.versionId,match.direction)
   if(cached.size<2||cached.none{it.id.endsWith(":${match.nextStopId}")})
    throw IllegalStateException("Route audio must be synced online once before offline trips")
   if(store.resolveAutoTrip(active.id,match.routeId,match.versionId,match.direction,match.completedSequence)!=1)
    throw IllegalStateException("Trip changed during route detection")
   requestSync()
   return active.copy(routeVersion=match.versionId,routeId=match.routeId,direction=match.direction,
    currentStop=match.completedSequence,announcedStop=match.completedSequence)
  }
  if(manifest.getString("version_id")!=match.versionId)throw IllegalStateException("Route version changed")
  val credential=CredentialStore(this).load()?:throw IllegalStateException("Device not activated")
  AnnouncementAudio.cacheManifest(this,manifest,credential)
  val cached=mutableListOf<CachedStop>()
  for(direction in listOf("up","down")){
   val items=manifest.optJSONArray(direction)?:continue
   for(index in 0 until items.length()){
    val item=items.getJSONObject(index)
    cached+=CachedStop("${match.versionId}:$direction:${item.getString("id")}",match.versionId,direction,
     item.getInt("sequence"),item.getString("name"),item.optString("name_hi"),item.optString("name_mr"),
     item.optString("name_gu"),item.getDouble("latitude"),item.getDouble("longitude"),item.optJSONObject("audio")?.toString())
   }
  }
  if(cached.none{it.direction==match.direction&&it.id.endsWith(":${match.nextStopId}")})
   throw IllegalStateException("Next stop changed")
  store.replaceStops(match.versionId,cached)
  manifest.optJSONArray("announcement_languages")?.let{getSharedPreferences("announcements",0).edit().putString("languages",it.toString()).apply()}
  if(store.resolveAutoTrip(active.id,match.routeId,match.versionId,match.direction,match.completedSequence)!=1)
   throw IllegalStateException("Trip changed during route detection")
  requestSync()
  return active.copy(routeVersion=match.versionId,routeId=match.routeId,direction=match.direction,
   currentStop=match.completedSequence,announcedStop=match.completedSequence)
 }
 private fun canSpeakAnyLanguage():Boolean{
  if(!speechReady)return false
  return languages().any{offlineVoice(locales.getValue(it))!=null}
 }
 private suspend fun refreshRouteAudio(){
  val active=store.activeOnce()?:return
  val routeId=active.routeId?:return
  val credential=CredentialStore(this).load()?:return
  val manifest=DeviceApi(CredentialStore(this)).get("device/routes/$routeId")
  if(manifest.optString("version_id")!=active.routeVersion)return
  AnnouncementAudio.cacheManifest(this,manifest,credential)
  for(direction in listOf("up","down")){
   val items=manifest.optJSONArray(direction)?:continue
   for(index in 0 until items.length()){
    val item=items.getJSONObject(index)
    store.updateStopAudio("${active.routeVersion}:$direction:${item.getString("id")}",active.routeVersion,item.optJSONObject("audio")?.toString())
   }
  }
  manifest.optJSONArray("announcement_languages")?.let{getSharedPreferences("announcements",0).edit().putString("languages",it.toString()).apply()}
 }
 private fun offlineVoice(language:Locale):Voice?=speech.voices?.firstOrNull{it.locale.language==language.language&&!it.isNetworkConnectionRequired}
 private fun speakStop(tripId:String,stop:CachedStop,onFinished:(Boolean)->Unit):Boolean{
  val cached=AnnouncementAudio.filesForStop(this,stop,languages())
  if(cached!=null)return AnnouncementAudio.play(this,cached,onFinished)
  val messages=mapOf("en" to "Next stop: ${stop.name}. Please prepare to alight.","hi" to "अगला स्टॉप: ${stop.nameHi?.takeIf{it.isNotBlank()}?:stop.name}। कृपया उतरने के लिए तैयार रहें।","mr" to "पुढील थांबा: ${stop.nameMr?.takeIf{it.isNotBlank()}?:stop.name}. कृपया उतरण्यासाठी तयार राहा.","gu" to "આગળનું સ્ટોપ: ${stop.nameGu?.takeIf{it.isNotBlank()}?:stop.name}. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.")
  var queued=false
  languages().forEachIndexed{index,code->
   speech.voice=offlineVoice(locales.getValue(code))?:return@forEachIndexed
   val message=messages.getValue(code)
   if(speech.speak(message,TextToSpeech.QUEUE_ADD,Bundle(),"$tripId:${stop.sequence}:$index")==TextToSpeech.SUCCESS)queued=true
  }
  return queued
 }
 private suspend fun syncPending()=syncMutex.withLock{
  runCatching{syncPendingTrips(store,DeviceApi(CredentialStore(this)))}
  for(attempt in store.pendingAnnouncements()){
   val body=JSONObject().put("trip_id",attempt.tripId).put("stop_id",serverStopId(attempt.stopId))
    .put("status",attempt.status).put("languages",JSONArray(attempt.languages))
    .put("occurred_at",Instant.ofEpochMilli(attempt.occurredAt).toString())
   attempt.etaSeconds?.let{body.put("eta_seconds",it)}
   try{DeviceApi(CredentialStore(this)).put("device/announcements/${attempt.id}",body);store.markAnnouncementUploaded(attempt.id)}
   catch(_:Exception){break}
  }
  val pending=store.pending();if(pending.isEmpty())return@withLock
  val events=JSONArray();pending.forEach{event->
   val body=JSONObject().put("id",event.id).put("sequence",event.sequence)
    .put("recorded_at",Instant.ofEpochMilli(event.recordedAt).toString()).put("latitude",event.latitude)
    .put("longitude",event.longitude).put("accuracy_m",event.accuracy.coerceIn(0f,500f))
    .put("speed_mps",event.speed.coerceIn(0f,100f))
   if(store.tripById(event.tripId)?.routeId!=null)body.put("trip_id",event.tripId)
   events.put(body)
  }
  try{DeviceApi(CredentialStore(this)).post("device/locations",JSONObject().put("events",events));store.markUploaded(pending.map{it.id})}
 catch(_:Exception){/* Keep the offline batch for retry on the next fix or restart. */}
 }
 override fun onBind(intent:Intent?)=null
 override fun onDestroy(){if(::locationManager.isInitialized)locationManager.removeUpdates(this);if(::speech.isInitialized)speech.shutdown();scope.cancel();super.onDestroy()}
}
