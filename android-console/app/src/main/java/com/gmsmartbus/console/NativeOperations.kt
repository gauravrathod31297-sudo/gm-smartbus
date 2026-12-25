package com.gmsmartbus.console

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.net.URLEncoder

@Composable internal fun NativeDeviceSecurityPanel(data:JSONObject?,api:NativeApi,workspace:String,onChanged:()->Unit,onExpired:()->Unit){
 val scope=rememberCoroutineScope()
 var password by remember(workspace){mutableStateOf("")}
 var repeat by remember(workspace){mutableStateOf("")}
 var busy by remember{mutableStateOf(false)}
 var error by remember{mutableStateOf("")}
 var notice by remember{mutableStateOf("")}
 val configured=data?.optBoolean("configured")?:false
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
  Text("Device security",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold,color=ink)
  Text("Set the password needed to deactivate a paired bus device. Only authorized administrators should know it.",color=muted)
  Card(colors=CardDefaults.cardColors(containerColor=Color.White)){Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
   Text(if(configured)"Password configured" else "No password configured",fontWeight=FontWeight.Bold,color=dark)
   OutlinedTextField(password,{password=it},label={Text(if(configured)"New deactivation password" else "Create deactivation password")},singleLine=true,visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
   OutlinedTextField(repeat,{repeat=it},label={Text("Repeat password")},singleLine=true,visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
   if(notice.isNotBlank())Text(notice,color=green)
   Button(enabled=!busy&&password.length in 12..128&&password==repeat,onClick={scope.launch{
    busy=true;error="";notice=""
    try{
     val path="/deployment/device-security"+(if(BuildConfig.APP_MODE=="platform")"?workspace="+URLEncoder.encode(workspace,"UTF-8") else "")
     withContext(Dispatchers.IO){api.mutate(path,"PUT",JSONObject().put("password",password))}
     password="";repeat="";notice="Device password saved";onChanged()
    }catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Could not save password"}
    catch(e:Exception){error=e.message?:"Could not save password"}finally{busy=false}
   }}){Text(if(busy)"Saving…" else "Save password")}
  }}
  Text("Android cannot block uninstall on a personal phone. Device-owner management is required to enforce that policy.",color=muted,style=MaterialTheme.typography.bodySmall)
 }
}

private val releaseKinds=listOf("android" to "Android driver","linux" to "Linux bus agent","admin_platform" to "Super Admin APK","admin_client" to "Client Admin APK")

@Composable internal fun NativeReleaseManagerPanel(data:JSONObject?,api:NativeApi,onChanged:()->Unit,onExpired:()->Unit){
 val scope=rememberCoroutineScope()
 val draft=remember(data){mutableStateMapOf<String,JSONObject>().apply{releaseKinds.forEach{(kind,_)->put(kind,data?.optJSONObject(kind)?.let{JSONObject(it.toString())}?:JSONObject())}}}
 var busy by remember{mutableStateOf(false)}
 var error by remember{mutableStateOf("")}
 var notice by remember{mutableStateOf("")}
 var confirming by remember{mutableStateOf(false)}
 fun edit(kind:String,key:String,value:String){draft[kind]=JSONObject(draft[kind]?.toString()?:"{}").put(key,value)}
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
  Text("Release management",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold,color=ink)
  Text("Publish only tested, signed files. The download must be available over HTTPS and its SHA-256 must match.",color=muted)
  releaseKinds.forEach{(kind,title)->
   val item=draft[kind]?:JSONObject()
   Card(colors=CardDefaults.cardColors(containerColor=Color.White)){Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text(title,fontWeight=FontWeight.Bold,color=dark)
    OutlinedTextField(item.optString("url"),{edit(kind,"url",it)},label={Text("HTTPS download URL")},singleLine=true,modifier=Modifier.fillMaxWidth())
    OutlinedTextField(item.optString("version"),{edit(kind,"version",it)},label={Text("Version")},singleLine=true,modifier=Modifier.fillMaxWidth())
    OutlinedTextField(item.optString("sha256"),{edit(kind,"sha256",it)},label={Text("SHA-256 checksum")},singleLine=true,modifier=Modifier.fillMaxWidth())
    if(kind!="linux"){
     OutlinedTextField(if(item.isNull("build_code"))"" else item.optString("build_code"),{edit(kind,"build_code",it)},label={Text("APK build code")},singleLine=true,modifier=Modifier.fillMaxWidth())
    }
    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
     listOf("update","rollback").forEach{action->FilterChip(selected=item.optString("action","update")==action,onClick={edit(kind,"action",action)},label={Text(action.replaceFirstChar{it.uppercase()})})}
    }
   }}
  }
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  if(notice.isNotBlank())Text(notice,color=green)
  Button(enabled=!busy,onClick={confirming=true},modifier=Modifier.fillMaxWidth()){Text("Review and publish releases")}
 }
 if(confirming)AlertDialog(onDismissRequest={confirming=false},title={Text("Publish release changes?")},text={Text("All Android and Linux devices can receive these update links. Verify signatures, checksums and build codes before continuing.")},
  confirmButton={TextButton(onClick={confirming=false;scope.launch{
   busy=true;error="";notice=""
   try{
    val body=JSONObject()
    releaseKinds.forEach{(kind,_)->
     val item=draft[kind]?:JSONObject();val url=item.optString("url").trim()
     if(url.isBlank())body.put(kind,JSONObject.NULL) else{
      require(url.startsWith("https://")){"$kind requires an HTTPS URL"}
      require(item.optString("version").isNotBlank()){ "$kind needs a version" }
      require(item.optString("sha256").matches(Regex("[0-9a-fA-F]{64}"))){"$kind needs a 64-character SHA-256"}
      val release=JSONObject().put("url",url).put("version",item.optString("version").trim())
       .put("sha256",item.optString("sha256").lowercase()).put("action",item.optString("action","update"))
      val code=item.optString("build_code").toIntOrNull()
      if(kind.startsWith("admin_"))require(code!=null&&code>0){"$kind needs a positive build code"}
      if(code!=null&&code>0)release.put("build_code",code)
      body.put(kind,release)
     }
    }
    withContext(Dispatchers.IO){api.mutate("/deployment","PUT",body)}
    notice="Release links published";onChanged()
   }catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Publish failed"}
   catch(e:Exception){error=e.message?:"Publish failed"}finally{busy=false}
  }}){Text("Publish")}},dismissButton={TextButton(onClick={confirming=false}){Text("Cancel")}})
}
