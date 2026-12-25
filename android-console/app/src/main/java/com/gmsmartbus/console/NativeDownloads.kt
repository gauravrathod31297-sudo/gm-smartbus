package com.gmsmartbus.console

import android.content.Intent
import android.net.Uri
import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import org.json.JSONArray
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable internal fun NativeDownloadsPanel(data:JSONObject?,api:NativeApi){
 val context=LocalContext.current
 val scope=rememberCoroutineScope()
 var update by remember{mutableStateOf<JSONObject?>(null)}
 var updateStatus by remember{mutableStateOf("Not checked yet")}
 var checking by remember{mutableStateOf(false)}
 var notificationsEnabled by remember{mutableStateOf(ReleaseUpdates.notificationsAllowed(context))}
 var recipients by remember{mutableStateOf(JSONArray())}
 var recipient by remember{mutableStateOf("")}
 var emailStatus by remember{mutableStateOf("")}
 var sending by remember{mutableStateOf(false)}
 LaunchedEffect(Unit){runCatching{withContext(Dispatchers.IO){api.getArray("/deployment/recipients")}}.onSuccess{recipients=it}}
 val permission=rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()){notificationsEnabled=it}
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
  Text("Downloads",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
  Text("Published installers for bus devices and administration. Install only releases approved by your company.",color=muted)
  Card(colors=CardDefaults.cardColors(containerColor=Color(0xFFE7F4EF))){Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(9.dp)){
   Text("This dashboard",fontWeight=FontWeight.Bold,color=dark)
   Text("${BuildConfig.APP_TITLE} · ${BuildConfig.VERSION_NAME} (build ${BuildConfig.VERSION_CODE})",color=muted)
   Text(updateStatus,color=if(ReleaseUpdates.valid(update))green else muted)
   Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
    Button(enabled=!checking,onClick={scope.launch{checking=true;updateStatus="Checking…";try{
     update=withContext(Dispatchers.IO){api.availableRelease()}
     updateStatus=if(ReleaseUpdates.valid(update))"${if(update?.optString("action")=="rollback")"Stable release" else "Update"} ${update?.optString("version")} available" else "Up to date"
     update?.takeIf(ReleaseUpdates::valid)?.let{ReleaseUpdates.notifyOnce(context,it)}
    }catch(e:Exception){updateStatus=e.message?:"Update check failed"}finally{checking=false}}}){Text("Check for updates")}
   }
   if(ReleaseUpdates.valid(update))Button(onClick={val url=update!!.optString("url");context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(url)))}){Text("Download update")}
   if(Build.VERSION.SDK_INT>=33&&!notificationsEnabled)OutlinedButton(onClick={permission.launch(Manifest.permission.POST_NOTIFICATIONS)}){Text("Enable update notifications")}
   else Text("Update notifications enabled · checked on app open and periodically",color=muted,style=MaterialTheme.typography.bodySmall)
  }}
  (listOf("android" to "Android bus device","linux" to "Linux bus device","admin_client" to "Client Admin app")+
   (if(BuildConfig.APP_MODE=="platform")listOf("admin_platform" to "Super Admin app") else emptyList())).forEach{(key,title)->
   val artifact=data?.optJSONObject(key)
   Card(colors=CardDefaults.cardColors(containerColor=Color.White)){
    Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(7.dp)){
     Text(title,fontWeight=FontWeight.Bold)
     Text(if(artifact==null)"No release published" else "Version "+artifact.optString("version")+" · "+artifact.optString("action","update"),color=muted)
     if(artifact!=null){
      Text("SHA-256: "+artifact.optString("sha256"),style=MaterialTheme.typography.bodySmall,color=muted)
      Button(onClick={val url=artifact.optString("url");if(url.startsWith("https://"))context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(url)))}){Text("Open download")}
     }
    }
   }
  }
  if(recipients.length()>0)Card(colors=CardDefaults.cardColors(containerColor=Color.White)){Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
   Text("Email installation links",fontWeight=FontWeight.Bold)
   Text("Choose an authorized ${if(BuildConfig.APP_MODE=="platform")"company administrator" else "company user"}.",color=muted)
   var expanded by remember{mutableStateOf(false)}
   Box{OutlinedButton(onClick={expanded=true}){Text(if(recipient.isBlank())"Choose recipient" else recipient)}
    DropdownMenu(expanded=expanded,onDismissRequest={expanded=false}){(0 until recipients.length()).mapNotNull{recipients.optJSONObject(it)}.forEach{person->
     DropdownMenuItem(text={Text(person.optString("label")+" · "+person.optString("email"))},onClick={recipient=person.optString("email");expanded=false})
    }}}
   Button(enabled=recipient.isNotBlank()&&!sending,onClick={scope.launch{sending=true;emailStatus="";try{
    withContext(Dispatchers.IO){api.mutate("/deployment/email","POST",JSONObject().put("recipient",recipient))}
    emailStatus="Installation email queued"
   }catch(e:Exception){emailStatus=e.message?:"Could not queue email"}finally{sending=false}}}){Text(if(sending)"Sending…" else "Send installation links")}
   if(emailStatus.isNotBlank())Text(emailStatus,color=muted)
  }}
 }
}
