package com.gmsmartbus.device

import android.content.Context
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.runBlocking

object AnnouncementControls {
 private val supported=listOf("en","hi","mr","gu")
 private val locales=mapOf("en" to Locale.ENGLISH,"hi" to Locale.forLanguageTag("hi-IN"),
  "mr" to Locale.forLanguageTag("mr-IN"),"gu" to Locale.forLanguageTag("gu-IN"))
 private val names=mapOf("en" to "GM SmartBus test stop","hi" to "जी एम स्मार्टबस परीक्षण स्टॉप",
  "mr" to "जी एम स्मार्टबस चाचणी थांबा","gu" to "જી એમ સ્માર્ટબસ પરીક્ષણ સ્ટોપ")
 private val templates=mapOf("en" to "Next stop: %s. Please prepare to alight.",
  "hi" to "अगला स्टॉप: %s। कृपया उतरने के लिए तैयार रहें।",
  "mr" to "पुढील थांबा: %s. कृपया उतरण्यासाठी तयार राहा.",
  "gu" to "આગળનું સ્ટોપ: %s. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.")
 fun languages(context:Context):List<String>{
  val raw=context.getSharedPreferences("announcements",0).getString("languages",null)?:return supported
  return runCatching{val array=JSONArray(raw);(0 until array.length()).map{array.getString(it)}.filter{it in supported}.distinct().ifEmpty{supported}}.getOrDefault(supported)
 }
 fun saveLanguages(context:Context,selected:List<String>){
  require(selected.isNotEmpty()&&selected.size==selected.distinct().size&&selected.all{it in supported})
  context.getSharedPreferences("announcements",0).edit().putString("languages",JSONArray(selected).toString()).apply()
 }
 fun schedule(context:Context){
  val constraints=Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build()
  val request=PeriodicWorkRequestBuilder<AnnouncementControlWorker>(15,TimeUnit.MINUTES).setConstraints(constraints).build()
  WorkManager.getInstance(context).enqueueUniquePeriodicWork("smartbus-announcement-controls",ExistingPeriodicWorkPolicy.KEEP,request)
 }
 fun cancel(context:Context){WorkManager.getInstance(context).cancelUniqueWork("smartbus-announcement-controls")}

 @Synchronized fun syncOnce(context:Context){
  if(CredentialStore(context).load()==null)return
  val api=DeviceApi(CredentialStore(context))
  val incoming=api.get("device/announcement-settings").getJSONArray("languages")
  val selected=(0 until incoming.length()).map{incoming.getString(it)}
  if(selected.isNotEmpty()&&selected.size==selected.distinct().size&&selected.all{it in supported})saveLanguages(context,selected)
  val commands=api.list("device/commands")
  val preferences=context.getSharedPreferences("announcements",0)
  var receipts=runCatching{JSONObject(preferences.getString("command_receipts","{}")?:"{}")}.getOrDefault(JSONObject())
  for(index in 0 until commands.length()){
   val command=commands.getJSONObject(index)
   if(command.optString("kind")!="announcement_test")continue
   val id=command.getString("id")
   val result=if(receipts.has(id))receipts.getJSONObject(id) else {
    val failure=playTest(context,languages(context))
    val outcome=JSONObject().put("status",if(failure==null)"done" else "failed")
     .put("result",failure?:"Playback completed")
    receipts.put(id,outcome)
    if(receipts.length()>20){
     val last=JSONObject();val keys=receipts.keys().asSequence().toList().takeLast(20)
     for(key in keys)last.put(key,receipts.getJSONObject(key))
     receipts=last
    }
    preferences.edit().putString("command_receipts",receipts.toString()).commit()
    outcome
   }
   api.post("device/commands/$id/ack",result)
  }
 }

 /** Returns a failure message, or null only after the speech engine finishes every selected language. */
 fun playTest(context:Context,selected:List<String>):String?{
  if(selected.isEmpty())return "Select at least one announcement language"
  val sample=runCatching{runBlocking{
   val store=(context.applicationContext as SmartBusApp).db.store()
   val active=store.activeOnce()
   if(active!=null&&active.direction in listOf("up","down")){
    val stops=store.stopsOnce(active.routeVersion,active.direction)
    stops.firstOrNull{it.sequence>active.currentStop}?:stops.firstOrNull()
   }else store.sampleStopOnce()
  }}.getOrNull()
  val files=sample?.let{AnnouncementAudio.filesForStop(context,it,selected)}
  if(files!=null){
   val finished=CountDownLatch(1)
   var played=false
   AnnouncementAudio.play(context,files){success->played=success;finished.countDown()}
   return if(finished.await(90,TimeUnit.SECONDS)&&played)null else "Downloaded announcement audio playback failed"
  }
  val initialized=CountDownLatch(1)
  var initStatus=TextToSpeech.ERROR
  val tts=TextToSpeech(context.applicationContext){status->initStatus=status;initialized.countDown()}
  try{
   if(!initialized.await(10,TimeUnit.SECONDS)||initStatus!=TextToSpeech.SUCCESS)return "Android speech engine unavailable"
   for(code in selected){
    val locale=locales[code]?:return "Unsupported announcement language"
    val voice=tts.voices?.firstOrNull{it.locale.language==locale.language&&!it.isNetworkConnectionRequired}
     ?:return "Offline $code voice not installed"
    tts.voice=voice
    val finished=CountDownLatch(1)
    var failed=false
    val utteranceId=UUID.randomUUID().toString()
    tts.setOnUtteranceProgressListener(object:UtteranceProgressListener(){
     override fun onStart(id:String){}
     override fun onDone(id:String){if(id==utteranceId)finished.countDown()}
     override fun onError(id:String){if(id==utteranceId){failed=true;finished.countDown()}}
    })
    val accepted=tts.speak(templates.getValue(code).format(names.getValue(code)),TextToSpeech.QUEUE_FLUSH,Bundle(),utteranceId)
    if(accepted!=TextToSpeech.SUCCESS||!finished.await(30,TimeUnit.SECONDS)||failed)return "Android speech playback failed for $code"
   }
   return null
  }catch(_:InterruptedException){Thread.currentThread().interrupt();return "Android speech test interrupted"}
  finally{tts.shutdown()}
 }
}

class AnnouncementControlWorker(context:Context,parameters:WorkerParameters):CoroutineWorker(context,parameters){
 override suspend fun doWork():Result=try{
  AnnouncementControls.syncOnce(applicationContext)
  Result.success()
 }catch(_:Exception){Result.retry()}
}
