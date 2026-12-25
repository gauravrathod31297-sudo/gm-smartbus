package com.gmsmartbus.console

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.spec.GCMParameterSpec

internal class ApiError(val status:Int,message:String):Exception(message)

private class SavedSession(context:Context){
 private val prefs=context.getSharedPreferences("native-console-session",Context.MODE_PRIVATE)
 private val alias="gm-smartbus-native-session"
 private fun key():javax.crypto.SecretKey{
  val store=KeyStore.getInstance("AndroidKeyStore").apply{load(null)}
  return (store.getKey(alias,null) as? javax.crypto.SecretKey)?:KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore").apply{
   init(KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
    .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
  }.generateKey()
 }
 fun load():Pair<String,String>?=prefs.getString("session",null)?.let{raw->runCatching{
  val bytes=Base64.decode(raw,Base64.NO_WRAP)
  val cipher=Cipher.getInstance("AES/GCM/NoPadding")
  cipher.init(Cipher.DECRYPT_MODE,key(),GCMParameterSpec(128,bytes.copyOfRange(0,12)))
  val value=JSONObject(String(cipher.doFinal(bytes.copyOfRange(12,bytes.size))))
  value.getString("cookie") to value.getString("csrf")
 }.getOrNull()}
 fun save(cookie:String,csrf:String){
  val cipher=Cipher.getInstance("AES/GCM/NoPadding");cipher.init(Cipher.ENCRYPT_MODE,key())
  val data=JSONObject().put("cookie",cookie).put("csrf",csrf).toString().toByteArray()
  prefs.edit().putString("session",Base64.encodeToString(cipher.iv+cipher.doFinal(data),Base64.NO_WRAP)).apply()
 }
 fun clear(){prefs.edit().clear().apply()}
}

internal class NativeApi(context:Context){
 private val saved=SavedSession(context)
 private val base="https://smartbus.example.com/api"
 private val origin="https://smartbus.example.com"
 private var cookie:String?=saved.load()?.first
 private var csrf:String?=saved.load()?.second
 @Volatile var selectedWorkspace:String=""

 private fun request(path:String,method:String="GET",body:JSONObject?=null):Pair<String,String?>{
  val tenantPath=path.startsWith("/fleet/")||path.startsWith("/routes")||path.startsWith("/stops")||path.startsWith("/quick-setup")||path.startsWith("/reports/")
  val selected=selectedWorkspace
  val scoped=if(BuildConfig.APP_MODE=="platform"&&tenantPath&&selected.isNotBlank())
   path+(if(path.contains('?'))"&" else "?")+"workspace="+java.net.URLEncoder.encode(selected,"UTF-8") else path
  val connection=URL(base+scoped).openConnection() as HttpURLConnection
  try{
   connection.connectTimeout=10000;connection.readTimeout=15000;connection.requestMethod=method
   connection.instanceFollowRedirects=false
   connection.setRequestProperty("Accept","application/json")
   connection.setRequestProperty("User-Agent","GM-SmartBus-Native/${BuildConfig.VERSION_NAME}")
   cookie?.let{connection.setRequestProperty("Cookie",it)}
   if(method!="GET"){
    connection.setRequestProperty("Origin",origin)
    csrf?.let{connection.setRequestProperty("X-CSRF-Token",it)}
   }
   if(body!=null){connection.setRequestProperty("Content-Type","application/json");connection.doOutput=true
    connection.outputStream.use{it.write(body.toString().toByteArray(Charsets.UTF_8))}}
   val status=connection.responseCode
   val response=(if(status in 200..299)connection.inputStream else connection.errorStream)?.bufferedReader()?.use{it.readText()}?:"{}"
   if(status !in 200..299){val message=runCatching{JSONObject(response).optString("detail")}.getOrNull().orEmpty()
    throw ApiError(status,message.ifBlank{"Request failed ($status)"})}
   val setCookie=connection.headerFields.entries.firstOrNull{it.key?.equals("Set-Cookie",true)==true}
    ?.value?.firstOrNull{it.startsWith("gm_session=")}
    ?.substringBefore(';')
   return response to setCookie
  }finally{connection.disconnect()}
 }
 fun getObject(path:String)=JSONObject(request(path).first)
 fun getArray(path:String)=org.json.JSONArray(request(path).first)
 fun getText(path:String)=request(path).first
 fun mutate(path:String,method:String,body:JSONObject?=null)=JSONObject(request(path,method,body).first)
 fun availableRelease():JSONObject?=getObject("/deployment/admin-releases").optJSONObject(BuildConfig.APP_MODE)
 fun login(email:String,password:String):JSONObject=getObjectPost("/auth/login",JSONObject().put("email",email.trim()).put("password",password))
 fun requestPasswordReset(email:String):JSONObject=getObjectPost("/auth/challenge",JSONObject().put("email",email.trim()).put("purpose","reset"))
 fun completePasswordReset(workspace:String,challenge:String,otp:String,newPassword:String):JSONObject=
  getObjectPost("/auth/verify",JSONObject().put("workspace",workspace).put("challenge_id",challenge)
   .put("token",otp.trim()).put("password",newPassword))
 private fun getObjectPost(path:String,body:JSONObject)=JSONObject(request(path,"POST",body).first)
 fun verify(workspace:String,challenge:String,otp:String):JSONObject{
  val (response,newCookie)=request("/auth/verify","POST",JSONObject()
   .put("workspace",workspace).put("challenge_id",challenge).put("token",otp.trim()))
  val sessionCookie=newCookie?:error("Sign-in cookie was not returned")
  val sessionCsrf=JSONObject(response).getString("csrf")
  cookie=sessionCookie;csrf=sessionCsrf;saved.save(sessionCookie,sessionCsrf)
  return profile()
 }
 fun profile():JSONObject{
  val result=getObject("/auth/me")
  val platform=result.optString("code")=="platform"
  if(platform!=(BuildConfig.APP_MODE=="platform")){
   runCatching{request("/auth/logout","POST")};clear()
   throw ApiError(403,if(BuildConfig.APP_MODE=="platform")"Use the Client Admin app for this account" else "Use the Super Admin app for this account")
  }
  return result
 }
 fun restore():JSONObject?{
  if(cookie.isNullOrBlank())return null
  return try{profile()}catch(error:ApiError){if(error.status==401||error.status==403)clear();throw error}
 }
 fun logout(){runCatching{request("/auth/logout","POST")};clear()}
 private fun clear(){cookie=null;csrf=null;saved.clear()}
}
