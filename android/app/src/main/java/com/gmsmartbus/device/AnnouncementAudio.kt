package com.gmsmartbus.device

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.media.MediaPlayer
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

object AnnouncementAudio {
 @Volatile private var activePlayer:MediaPlayer?=null
 @Volatile private var playing=false
 private fun hex(bytes:ByteArray)=MessageDigest.getInstance("SHA-256").digest(bytes).joinToString(""){"%02x".format(it)}
 private fun directory(context:Context)=File(context.filesDir,"announcement-audio").apply{mkdirs()}

 /** Download route assets before departure, keeping only checksum-verified WAV files. */
 fun cacheManifest(context:Context,manifest:JSONObject,token:String):Int{
  var downloaded=0
  val origin=URL(BuildConfig.API_BASE_URL)
  for(direction in listOf("up","down")){
   val stops=manifest.optJSONArray(direction)?:continue
   for(index in 0 until stops.length()){
    val audio=stops.getJSONObject(index).optJSONObject("audio")?:continue
    for(language in audio.keys()){
     val asset=audio.getJSONObject(language)
     val hash=asset.optString("sha256")
     val path=asset.optString("url")
     if(!hash.matches(Regex("[0-9a-f]{64}"))||!path.startsWith("/api/device/audio/"))continue
     val file=File(directory(context),"$hash.wav")
     if(file.isFile&&hex(file.readBytes())==hash)continue
     try{
      val url=URL(origin.protocol,origin.host,origin.port,path)
      val connection=url.openConnection() as HttpURLConnection
      try{
       connection.connectTimeout=10000;connection.readTimeout=30000
       connection.setRequestProperty("Authorization","Bearer $token")
       if(connection.responseCode !in 200..299)continue
       val bytes=connection.inputStream.use{stream->
        val output=ByteArrayOutputStream()
        val buffer=ByteArray(8192)
        while(output.size()<=5_000_000){val count=stream.read(buffer);if(count<0)break;output.write(buffer,0,count)}
        output.toByteArray()
       }
       if(bytes.size>5_000_000||hex(bytes)!=hash)continue
       val temporary=File(directory(context),"$hash.tmp")
       temporary.writeBytes(bytes)
       if(!temporary.renameTo(file)){temporary.delete();continue}
       downloaded++
      }finally{connection.disconnect()}
     }catch(_:Exception){continue}
    }
   }
  }
  return downloaded
 }

 fun filesForStop(context:Context,stop:CachedStop,languages:List<String>):List<File>?{
  if(languages.isEmpty())return null
  val audio=runCatching{JSONObject(stop.audioJson?:"{}")}.getOrNull()?:return null
  val files=mutableListOf<File>()
  for(language in languages){
   val hash=audio.optJSONObject(language)?.optString("sha256")?:return null
   if(!hash.matches(Regex("[0-9a-f]{64}")))return null
   val file=File(directory(context),"$hash.wav")
   if(!file.isFile||hex(file.readBytes())!=hash)return null
   files+=file
  }
  return files
 }

 fun leadSeconds(stop:CachedStop,languages:List<String>):Double{
  val audio=runCatching{JSONObject(stop.audioJson?:"{}")}.getOrNull()?:return 17.0
  if(languages.any{!audio.has(it)})return 17.0
  val duration=languages.sumOf{audio.getJSONObject(it).optDouble("duration_seconds",0.0)}
  return (duration+2.0).coerceIn(17.0,45.0)
 }

 /** Hold the player and audio focus until every selected-language clip finishes. */
 @Synchronized fun play(context:Context,files:List<File>,onFinished:(Boolean)->Unit):Boolean{
  if(playing||files.isEmpty()){onFinished(false);return false}
  val manager=context.getSystemService(AudioManager::class.java)
  val attributes=AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
   .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
  val focus=AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
   .setAudioAttributes(attributes).build()
  if(manager.requestAudioFocus(focus)!=AudioManager.AUDIOFOCUS_REQUEST_GRANTED){onFinished(false);return false}
  playing=true
  fun finish(success:Boolean){
   synchronized(this){activePlayer?.release();activePlayer=null;playing=false}
   manager.abandonAudioFocusRequest(focus)
   onFinished(success)
  }
  fun playAt(index:Int){
   if(index==files.size){finish(true);return}
   val player=MediaPlayer()
   try{
    synchronized(this){activePlayer=player}
    player.setAudioAttributes(attributes)
    player.setDataSource(files[index].absolutePath)
    player.setOnPreparedListener{it.start()}
    player.setOnCompletionListener{it.release();synchronized(this){if(activePlayer===it)activePlayer=null};playAt(index+1)}
    player.setOnErrorListener{_,_,_->finish(false);true}
    player.prepareAsync()
   }catch(_:Exception){finish(false)}
  }
  playAt(0)
  return true
 }
}
