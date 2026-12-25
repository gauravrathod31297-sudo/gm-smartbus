package com.gmsmartbus.console

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

@Composable internal fun NativeSettingsPanel(page:String,data:JSONObject?,api:NativeApi,permissions:Set<String>,onChanged:()->Unit,onExpired:()->Unit){
 val scope=rememberCoroutineScope()
 val original=data?:JSONObject()
 val values=remember(page,data){mutableStateMapOf<String,String>().apply{
  listOf("display_name","accent_color","support_email","host","port","username","sender","password").forEach{put(it,original.optString(it,"").takeUnless{v->v=="null"}.orEmpty())}
 }}
 val initialLanguages=remember(data){original.optJSONArray("languages")?.let{array->(0 until array.length()).map(array::getString)}?:listOf("en","hi","mr","gu")}
 var languages by remember(data){mutableStateOf(initialLanguages)}
 var emailAlerts by remember(data){mutableStateOf(original.optBoolean("email_notifications"))}
 var tripAlerts by remember(data){mutableStateOf(original.optBoolean("trip_alerts"))}
 var deviceAlerts by remember(data){mutableStateOf(original.optBoolean("device_alerts"))}
 var tls by remember(data){mutableStateOf(original.optBoolean("tls",true))}
 var busy by remember{mutableStateOf(false)};var message by remember{mutableStateOf("")};var error by remember{mutableStateOf("")}
 fun save(path:String,body:JSONObject,success:String="Settings saved"){
  scope.launch{busy=true;error="";message=""
   try{withContext(Dispatchers.IO){api.mutate(path,"PUT",body)};message=success;onChanged()}
   catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Could not save"}
   catch(e:Exception){error=e.message?:"Could not save"}finally{busy=false}}
 }
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(15.dp)){
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  if(message.isNotBlank())Text(message,color=green)
  Card(shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=Color.White)){
   Column(Modifier.fillMaxWidth().padding(20.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
    when(page){
     "licence"->{
      Text("Subscription",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
      original.keys().asSequence().forEach{key->if(!original.isNull(key))Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
       Text(key.replace('_',' ').replaceFirstChar{it.uppercase()},color=muted);Text(original.optString(key),fontWeight=FontWeight.SemiBold)}}
      Text("Company licence changes are controlled by the Super Admin.",color=muted,style=MaterialTheme.typography.bodySmall)
     }
     "branding"->{
      Text("Company branding",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
      listOf("display_name" to "Display name","accent_color" to "Accent colour (#RRGGBB)","support_email" to "Support email").forEach{(key,label)->
       OutlinedTextField(values[key].orEmpty(),{values[key]=it},label={Text(label)},modifier=Modifier.fillMaxWidth(),singleLine=true)}
      Button(enabled=!busy&&values["display_name"].orEmpty().length>=2,onClick={save("/settings/branding",JSONObject()
       .put("display_name",values["display_name"]?.trim()).put("accent_color",values["accent_color"]?.trim())
       .put("support_email",values["support_email"]?.trim()?.ifBlank{null}))}){Text("Save branding")}
     }
     "smtp"->{
      Text("Email server",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
      Text(if(original.optBoolean("configured"))"Configured" else "Not configured",color=muted)
      listOf("host" to "SMTP host","port" to "Port","username" to "Username","sender" to "Sender email").forEach{(key,label)->
       OutlinedTextField(values[key].orEmpty(),{values[key]=it},label={Text(label)},modifier=Modifier.fillMaxWidth(),singleLine=true)}
      OutlinedTextField(values["password"].orEmpty(),{values["password"]=it},label={Text("Password (leave blank to keep saved password)")},
       modifier=Modifier.fillMaxWidth(),visualTransformation=PasswordVisualTransformation(),singleLine=true)
      Row(verticalAlignment=Alignment.CenterVertically){Switch(tls,{tls=it});Spacer(Modifier.width(10.dp));Text("Use TLS")}
      Button(enabled=!busy&&values["host"].orEmpty().isNotBlank()&&values["sender"].orEmpty().isNotBlank(),onClick={save("/settings/smtp",JSONObject()
       .put("host",values["host"]?.trim()).put("port",values["port"]?.toIntOrNull()?:587).put("username",values["username"]?.trim())
       .put("sender",values["sender"]?.trim()).put("password",values["password"].orEmpty()).put("tls",tls))}){Text("Save email server")}
      OutlinedButton(enabled=!busy,onClick={scope.launch{busy=true;error=""
       try{withContext(Dispatchers.IO){api.mutate("/settings/smtp/test","POST")};message="Test email queued"}
       catch(e:Exception){error=e.message?:"Test failed"}finally{busy=false}
      }}){Text("Send test email")}
     }
     "notifications"->{
      Text("Notification preferences",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
      Row(verticalAlignment=Alignment.CenterVertically){Switch(emailAlerts,{emailAlerts=it});Spacer(Modifier.width(10.dp));Text("Email notifications")}
      Row(verticalAlignment=Alignment.CenterVertically){Switch(tripAlerts,{tripAlerts=it});Spacer(Modifier.width(10.dp));Text("Trip alerts")}
      Row(verticalAlignment=Alignment.CenterVertically){Switch(deviceAlerts,{deviceAlerts=it});Spacer(Modifier.width(10.dp));Text("Device alerts")}
      Button(enabled=!busy,onClick={save("/notifications/preferences",JSONObject().put("email_notifications",emailAlerts)
       .put("trip_alerts",tripAlerts).put("device_alerts",deviceAlerts))}){Text("Save preferences")}
     }
     "announcements"->{
      Text("Announcement languages",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
      Text("Select the languages played by bus devices. Changes sync to devices.",color=muted)
      listOf("en" to "English","hi" to "Hindi","mr" to "Marathi","gu" to "Gujarati").forEach{(code,label)->
       Row(verticalAlignment=Alignment.CenterVertically){Checkbox(code in languages,{checked->languages=if(checked)languages+code else languages-code});Text(label)}}
      Button(enabled=!busy&&languages.isNotEmpty()&&"announcements.write" in permissions,onClick={save("/settings/announcements",JSONObject().put("languages",JSONArray(languages)))}){Text("Save languages")}
     }
    }
   }
  }
 }
}
