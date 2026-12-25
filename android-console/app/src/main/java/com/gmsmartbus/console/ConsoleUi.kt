package com.gmsmartbus.console

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

internal val dark=Color(0xFF103A31)
internal val green=Color(0xFF087D68)
internal val pale=Color(0xFFF3F7F5)
internal val ink=Color(0xFF172B2A)
internal val muted=Color(0xFF627673)

internal data class ConsolePage(val key:String,val title:String,val subtitle:String,val path:String?=null,val permission:String?=null)
private val platformPages=listOf(
 ConsolePage("overview","Overview","Platform performance",permission="dashboard.read"),
 ConsolePage("clients","Companies","Tenant accounts","/clients?limit=100",permission="clients.read"),
 ConsolePage("applications","Applications","Approval queue","/applications?limit=100",permission="clients.read"),
 ConsolePage("users","People","Platform users","/users?limit=100",permission="users.read"),
 ConsolePage("roles","Roles","Access control","/roles",permission="roles.read"),
 ConsolePage("setup","Complete setup","Selected company new bus",permission="fleet.write"),
 ConsolePage("buses","Buses","Selected company fleet","/fleet/buses?limit=100",permission="fleet.read"),
 ConsolePage("drivers","Drivers","Selected company drivers","/fleet/drivers?limit=100",permission="fleet.read"),
 ConsolePage("devices","Devices","Selected company devices","/fleet/devices?limit=100",permission="fleet.read"),
 ConsolePage("device-history","Removed devices","Selected company history","/fleet/devices/history?limit=100",permission="fleet.read"),
 ConsolePage("routes","Routes","Selected company routes","/routes?limit=100",permission="routes.read"),
 ConsolePage("stops","Stops","Selected company stops","/stops?limit=100",permission="routes.read"),
 ConsolePage("live","Live map","Selected company buses",permission="tracking.read"),
 ConsolePage("gps","GPS history","Selected company locations","/reports/gps?limit=100",permission="reports.read"),
 ConsolePage("device-events","Device events","Selected company events","/reports/device-events?limit=100",permission="reports.read"),
 ConsolePage("announcement-history","Playback history","Selected company announcements","/reports/announcements?limit=100",permission="reports.read"),
 ConsolePage("licence","Licence","Company subscriptions",permission="licences.read"),
 ConsolePage("downloads","Downloads","Published installers",permission="fleet.read"),
 ConsolePage("release-management","Release management","Publish signed installers",permission="settings.write"),
 ConsolePage("device-security","Device security","Company deactivation password",permission="settings.write"),
 ConsolePage("branding","Branding","Platform appearance",permission="settings.write"),
 ConsolePage("smtp","SMTP","Platform email",permission="settings.write"),
 ConsolePage("mail","Email delivery","Outbound mail","/mail?limit=100",permission="settings.write"),
 ConsolePage("audit","Audit logs","Activity trail","/audit?limit=100",permission="audit.read"),
 ConsolePage("notifications","Notifications","Alert preferences"),
 ConsolePage("sessions","Sessions","Active sign-ins","/sessions",permission="dashboard.read")
)
private val clientPages=listOf(
 ConsolePage("overview","Overview","Company performance",permission="dashboard.read"),
 ConsolePage("setup","Complete setup","Bus, device, route and stops",permission="fleet.write"),
 ConsolePage("buses","Buses","Fleet and assignments","/fleet/buses?limit=100",permission="fleet.read"),
 ConsolePage("drivers","Drivers","People behind the wheel","/fleet/drivers?limit=100",permission="fleet.read"),
 ConsolePage("devices","Devices","Tracker health","/fleet/devices?limit=100",permission="fleet.read"),
 ConsolePage("device-history","Removed devices","Deletion history","/fleet/devices/history?limit=100",permission="fleet.read"),
 ConsolePage("routes","Routes","Ordered journeys","/routes?limit=100",permission="routes.read"),
 ConsolePage("stops","Stops","Boarding locations","/stops?limit=100",permission="routes.read"),
 ConsolePage("live","Live map","Buses and route stops",permission="tracking.read"),
 ConsolePage("users","People","Company users","/users?limit=100",permission="users.read"),
 ConsolePage("roles","Roles","Access control","/roles",permission="roles.read"),
 ConsolePage("trips","Trips","Journey history","/reports/trips?limit=100",permission="reports.read"),
 ConsolePage("gps","GPS history","Recorded locations","/reports/gps?limit=100",permission="reports.read"),
 ConsolePage("device-events","Device events","Operations and alerts","/reports/device-events?limit=100",permission="reports.read"),
 ConsolePage("announcement-history","Playback history","Device announcements","/reports/announcements?limit=100",permission="reports.read"),
 ConsolePage("announcements","Announcements","Languages and playback",permission="announcements.read"),
 ConsolePage("licence","Licence","Subscription status",permission="licences.read"),
 ConsolePage("downloads","Downloads","Published installers",permission="fleet.read"),
 ConsolePage("device-security","Device security","Deactivation password",permission="settings.write"),
 ConsolePage("branding","Branding","Company appearance",permission="settings.write"),
 ConsolePage("smtp","SMTP","Company email",permission="settings.write"),
 ConsolePage("notifications","Notifications","Alert preferences"),
 ConsolePage("audit","Audit logs","Activity trail","/audit?limit=100",permission="audit.read"),
 ConsolePage("sessions","Sessions","Active sign-ins","/sessions",permission="dashboard.read")
)

private data class MenuSection(val title:String,val icon:androidx.compose.ui.graphics.vector.ImageVector,val pages:List<ConsolePage>)
private fun menuSections(pages:List<ConsolePage>):List<MenuSection>{
 val platform=BuildConfig.APP_MODE=="platform"
 val groups=listOf(
  Triple("Workspace",Icons.Default.Business,if(platform)listOf("clients","applications","licence") else emptyList()),
  Triple("Fleet",Icons.Default.DirectionsBus,listOf("setup","buses","drivers","devices","device-history")),
  Triple("Routes & tracking",Icons.Default.Route,listOf("routes","stops","live","announcements")),
  Triple("People & access",Icons.Default.People,listOf("users","roles","sessions")),
  Triple("Insights",Icons.Default.Assessment,listOf("trips","gps","device-events","announcement-history","audit")),
  Triple(if(platform)"Platform settings" else "Company settings",Icons.Default.Settings,listOf("branding","smtp","mail","notifications")+(if(platform)emptyList() else listOf("licence"))),
  Triple("Apps & downloads",Icons.Default.Download,listOf("downloads","release-management","device-security"))
 )
 return groups.mapNotNull{(title,icon,keys)->pages.filter{it.key in keys}.takeIf{it.isNotEmpty()}?.let{MenuSection(title,icon,it)}}
}

@Composable internal fun NativeConsole(){
 val context=LocalContext.current;val api=remember{NativeApi(context)};val scope=rememberCoroutineScope()
 var profile by remember{mutableStateOf<JSONObject?>(null)}
 var restoring by remember{mutableStateOf(true)};var restoreError by remember{mutableStateOf("")}
 var challenge by remember{mutableStateOf<JSONObject?>(null)}
 var email by remember{mutableStateOf("")};var password by remember{mutableStateOf("")};var otp by remember{mutableStateOf("")}
 var resetMode by remember{mutableStateOf(false)};var resetChallenge by remember{mutableStateOf<JSONObject?>(null)}
 var resetCode by remember{mutableStateOf("")};var newPassword by remember{mutableStateOf("")};var repeatPassword by remember{mutableStateOf("")}
 var busy by remember{mutableStateOf(false)};var authError by remember{mutableStateOf("")}
 var releaseOffer by remember{mutableStateOf<JSONObject?>(null)}
 LaunchedEffect(Unit){try{profile=withContext(Dispatchers.IO){api.restore()}}catch(e:Exception){restoreError=e.message?:"Connection unavailable"}finally{restoring=false}}
 LaunchedEffect(Unit){runCatching{withContext(Dispatchers.IO){api.availableRelease()}}.getOrNull()?.let{offer->
  if(ReleaseUpdates.valid(offer)){releaseOffer=offer;ReleaseUpdates.notifyOnce(context,offer)}
 }}
 if(profile==null){
  if(resetMode)PasswordResetPanel(email,{email=it},resetChallenge!=null,resetCode,{resetCode=it},newPassword,{newPassword=it},repeatPassword,{repeatPassword=it},busy,authError,
   onRequest={scope.launch{busy=true;authError="";try{resetChallenge=withContext(Dispatchers.IO){api.requestPasswordReset(email)};resetCode=""}catch(e:Exception){authError=e.message?:"Could not send reset code"}finally{busy=false}}},
   onComplete={scope.launch{if(newPassword!=repeatPassword){authError="Passwords do not match";return@launch};busy=true;authError="";try{val pending=resetChallenge?:return@launch
    withContext(Dispatchers.IO){api.completePasswordReset(pending.getString("workspace"),pending.getString("challenge_id"),resetCode,newPassword)}
    resetMode=false;resetChallenge=null;resetCode="";newPassword="";repeatPassword="";password="";authError="Password reset. Sign in with your new password."
   }catch(e:Exception){authError=e.message?:"Password reset failed"}finally{busy=false}}},
   onBack={resetMode=false;resetChallenge=null;resetCode="";newPassword="";repeatPassword="";authError=""})
  else LoginPanel(restoring,restoreError,challenge!=null,email,{email=it},password,{password=it},otp,{otp=it},busy,authError,
   onPasswordLogin={scope.launch{busy=true;authError="";try{challenge=withContext(Dispatchers.IO){api.login(email,password)};password="";otp=""}catch(e:Exception){authError=e.message?:"Sign in failed"}finally{busy=false}}},
   onVerify={scope.launch{busy=true;authError="";try{val pending=challenge?:return@launch
    profile=withContext(Dispatchers.IO){api.verify(pending.getString("workspace"),pending.getString("challenge_id"),otp)};otp="";challenge=null
   }catch(e:Exception){authError=e.message?:"Verification failed"}finally{busy=false}}},
   onBack={challenge=null;otp=""},onRetry={scope.launch{restoring=true;restoreError="";try{profile=withContext(Dispatchers.IO){api.restore()}}catch(e:Exception){restoreError=e.message?:"Connection unavailable"}finally{restoring=false}}},
   onForgot={resetMode=true;challenge=null;otp="";authError=""})
 }else ConsoleHome(api,profile!!,onSessionExpired={profile=null;challenge=null;authError="Session ended. Sign in again."},
  onLogout={scope.launch{withContext(Dispatchers.IO){api.logout()};profile=null;challenge=null;password="";otp=""}})
 releaseOffer?.let{offer->AlertDialog(onDismissRequest={releaseOffer=null},title={Text(if(offer.optString("action")=="rollback")"Stable app rollback" else "App update available")},
  text={Text("${BuildConfig.APP_TITLE} ${offer.optString("version")} is available. Install the signed APK to update this app.")},
  confirmButton={TextButton(onClick={context.startActivity(Intent(Intent.ACTION_VIEW,Uri.parse(offer.getString("url"))));releaseOffer=null}){Text("Download update")}},
  dismissButton={TextButton(onClick={releaseOffer=null}){Text("Later")}})}
}

@Composable private fun LoginPanel(restoring:Boolean,restoreError:String,waitingOtp:Boolean,email:String,onEmail:(String)->Unit,
 password:String,onPassword:(String)->Unit,otp:String,onOtp:(String)->Unit,busy:Boolean,error:String,
 onPasswordLogin:()->Unit,onVerify:()->Unit,onBack:()->Unit,onRetry:()->Unit,onForgot:()->Unit){
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).statusBarsPadding().navigationBarsPadding()
  .padding(horizontal=24.dp,vertical=34.dp),verticalArrangement=Arrangement.Center){
  Surface(color=dark,shape=RoundedCornerShape(22.dp),modifier=Modifier.size(62.dp)){
   Box(contentAlignment=Alignment.Center){Icon(Icons.Default.DirectionsBus,"GM SmartBus",tint=Color.White,modifier=Modifier.size(34.dp))}}
  Spacer(Modifier.height(24.dp));Text("GM / SMARTBUS",color=green,style=MaterialTheme.typography.labelLarge,fontWeight=FontWeight.Bold)
  Spacer(Modifier.height(7.dp));Text(BuildConfig.APP_TITLE,color=ink,style=MaterialTheme.typography.headlineLarge,fontWeight=FontWeight.Bold)
  Text(if(waitingOtp)"Enter the code sent to your email" else "Your fleet, on one native screen",color=muted,style=MaterialTheme.typography.bodyLarge)
  Spacer(Modifier.height(28.dp))
  Card(shape=RoundedCornerShape(24.dp),colors=CardDefaults.cardColors(containerColor=Color.White),elevation=CardDefaults.cardElevation(3.dp)){
   Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(16.dp)){
    if(restoring){CircularProgressIndicator();Text("Checking your session…")}
    else if(waitingOtp){
     Text("Email verification",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
     Text("A one-time code was sent to $email. It expires after 10 minutes.",color=muted)
     OutlinedTextField(otp,onOtp,label={Text("Email OTP")},singleLine=true,keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.NumberPassword),modifier=Modifier.fillMaxWidth())
     Button(onClick=onVerify,enabled=!busy&&otp.isNotBlank(),modifier=Modifier.fillMaxWidth().height(52.dp)){Text(if(busy)"Verifying…" else "Open dashboard")}
     TextButton(onClick=onBack){Text("Use a different account")}
    }else{
     Text("Sign in",style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
     OutlinedTextField(email,onEmail,label={Text("Work email")},singleLine=true,keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Email),modifier=Modifier.fillMaxWidth())
     OutlinedTextField(password,onPassword,label={Text("Password")},singleLine=true,visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
     Button(onClick=onPasswordLogin,enabled=!busy&&email.contains('@')&&password.isNotBlank(),modifier=Modifier.fillMaxWidth().height(52.dp)){Text(if(busy)"Signing in…" else "Continue with email OTP")}
     TextButton(onClick=onForgot,modifier=Modifier.align(Alignment.End)){Text("Forgot password?")}
    }
    if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
    if(restoreError.isNotBlank()){Text(restoreError,color=muted);TextButton(onClick=onRetry){Text("Retry connection")}}
   }
  }
  Spacer(Modifier.height(24.dp));Text("Secure company access · ${BuildConfig.VERSION_NAME}",color=muted,style=MaterialTheme.typography.labelMedium)
 }
}

@Composable private fun PasswordResetPanel(email:String,onEmail:(String)->Unit,hasChallenge:Boolean,otp:String,onOtp:(String)->Unit,
 newPassword:String,onNewPassword:(String)->Unit,repeatPassword:String,onRepeatPassword:(String)->Unit,busy:Boolean,error:String,
 onRequest:()->Unit,onComplete:()->Unit,onBack:()->Unit){
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).statusBarsPadding().navigationBarsPadding()
  .padding(horizontal=24.dp,vertical=30.dp),verticalArrangement=Arrangement.Center){
  Text("GM / SMARTBUS",color=green,fontWeight=FontWeight.Bold,style=MaterialTheme.typography.labelLarge)
  Spacer(Modifier.height(8.dp));Text("Reset password",color=ink,style=MaterialTheme.typography.headlineLarge,fontWeight=FontWeight.Bold)
  Text(if(hasChallenge)"Enter the email OTP and choose a new password." else "We will email a one-time reset code.",color=muted)
  Spacer(Modifier.height(25.dp))
  Card(shape=RoundedCornerShape(24.dp),colors=CardDefaults.cardColors(containerColor=Color.White),elevation=CardDefaults.cardElevation(3.dp)){
   Column(Modifier.fillMaxWidth().padding(22.dp),verticalArrangement=Arrangement.spacedBy(15.dp)){
    OutlinedTextField(email,onEmail,label={Text("Work email")},singleLine=true,readOnly=hasChallenge,
     keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.Email),modifier=Modifier.fillMaxWidth())
    if(hasChallenge){
     OutlinedTextField(otp,onOtp,label={Text("8-digit email OTP")},singleLine=true,
      keyboardOptions=KeyboardOptions(keyboardType=KeyboardType.NumberPassword),modifier=Modifier.fillMaxWidth())
     OutlinedTextField(newPassword,onNewPassword,label={Text("New password (14+ characters)")},singleLine=true,
      visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
     OutlinedTextField(repeatPassword,onRepeatPassword,label={Text("Repeat new password")},singleLine=true,
      visualTransformation=PasswordVisualTransformation(),modifier=Modifier.fillMaxWidth())
     Button(onClick=onComplete,enabled=!busy&&otp.isNotBlank()&&newPassword.length>=14&&repeatPassword.isNotBlank(),
      modifier=Modifier.fillMaxWidth().height(52.dp)){Text(if(busy)"Resetting…" else "Save new password")}
    }else Button(onClick=onRequest,enabled=!busy&&email.contains('@'),modifier=Modifier.fillMaxWidth().height(52.dp)){
     Text(if(busy)"Sending…" else "Send email OTP")}
    if(error.isNotBlank())Text(error,color=if(error.startsWith("Password reset."))green else MaterialTheme.colorScheme.error)
    TextButton(onClick=onBack){Text("Back to sign in")}
   }
  }
  Spacer(Modifier.height(18.dp));Text("Code expires in 10 minutes · ${BuildConfig.VERSION_NAME}",color=muted,style=MaterialTheme.typography.labelSmall)
 }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun ConsoleHome(api:NativeApi,profile:JSONObject,onSessionExpired:()->Unit,onLogout:()->Unit){
 val scope=rememberCoroutineScope();val permissions=profile.optJSONArray("permissions")?.let{(0 until it.length()).map(it::getString).toSet()}?:emptySet()
 val pages=(if(BuildConfig.APP_MODE=="platform")platformPages else clientPages).filter{it.permission==null||it.permission in permissions}
 if(pages.isEmpty()){Box(Modifier.fillMaxSize(),contentAlignment=Alignment.Center){Text("No dashboard permissions assigned")};return}
 var page by remember{mutableStateOf(pages.first().key)};var refresh by remember{mutableIntStateOf(0)}
 var offset by remember{mutableIntStateOf(0)}
 var loading by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")}
 var objectData by remember{mutableStateOf<JSONObject?>(null)};var rows by remember{mutableStateOf(JSONArray())}
 var locations by remember{mutableStateOf(JSONArray())};var routes by remember{mutableStateOf(JSONArray())}
 var workspaces by remember{mutableStateOf(JSONArray())}
 var workspace by remember{mutableStateOf("")}
 var workspaceInput by remember{mutableStateOf("")}
 val drawer=rememberDrawerState(DrawerValue.Closed);val selected=pages.firstOrNull{it.key==page}?:pages.first()
 val sections=remember(pages){menuSections(pages)}
 val expanded=remember{mutableStateMapOf<String,Boolean>()}
 LaunchedEffect(page){sections.firstOrNull{section->section.pages.any{it.key==page}}?.let{expanded[it.title]=true}}
 val needsWorkspace=BuildConfig.APP_MODE=="platform"&&page in setOf("setup","buses","drivers","devices","device-history","routes","stops","live","gps","device-events","announcement-history","device-security")
 LaunchedEffect(page,workspace){offset=0}
 LaunchedEffect(Unit){if(BuildConfig.APP_MODE=="platform")runCatching{withContext(Dispatchers.IO){api.getArray("/clients?limit=100")}}.onSuccess{workspaces=it}}
 LaunchedEffect(page,refresh,workspace,offset){if(needsWorkspace&&workspace.isBlank()){rows=JSONArray();locations=JSONArray();return@LaunchedEffect}
  api.selectedWorkspace=workspace
  while(true){loading=true;error=""
  try{when(page){
   "overview","licence","branding","smtp","notifications","announcements","downloads","release-management","device-security"->{
    val path=when(page){"overview"->"/dashboard";"licence"->"/licence";"branding"->"/settings/branding";"smtp"->"/settings/smtp";"notifications"->"/notifications/preferences";"downloads","release-management"->"/deployment";"device-security"->"/deployment/device-security"+(if(workspace.isNotBlank())"?workspace="+java.net.URLEncoder.encode(workspace,"UTF-8") else "");else->"/settings/announcements"}
    objectData=withContext(Dispatchers.IO){api.getObject(path)};rows=JSONArray()
   }
   "live"->{val pair=withContext(Dispatchers.IO){api.getArray("/fleet/locations") to api.getArray("/fleet/live-routes")};locations=pair.first;routes=pair.second}
   "setup"->{rows=JSONArray();objectData=null}
   else->{val path=selected.path?:error("No data endpoint")
    rows=withContext(Dispatchers.IO){api.getArray(path+(if(path.contains("limit=100"))"&offset="+offset else ""))}
    objectData=if(page in setOf("buses","drivers","devices"))runCatching{withContext(Dispatchers.IO){api.getObject(if(page=="buses")"/fleet/buses/analytics" else "/fleet/resources/analytics")}}.getOrNull() else null}
  }}catch(e:ApiError){if(e.status==401){onSessionExpired();return@LaunchedEffect};error=e.message?:"Data unavailable"}
   catch(e:Exception){error=e.message?:"Connection unavailable"}finally{loading=false}
  if(page!="live")break;delay(10000)
 }}
 ModalNavigationDrawer(drawerState=drawer,drawerContent={ModalDrawerSheet{
  Column(Modifier.fillMaxWidth().background(dark).padding(24.dp)){Icon(Icons.Default.DirectionsBus,null,tint=Color.White,modifier=Modifier.size(31.dp));Spacer(Modifier.height(14.dp))
   Text("GM SMARTBUS",color=Color.White,fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium)
   Text(profile.optString("name"),color=Color(0xFFC7E5D8));Text(profile.optString("role"),color=Color(0xFFC7E5D8),style=MaterialTheme.typography.labelMedium)}
  Column(Modifier.verticalScroll(rememberScrollState()).padding(bottom=16.dp)){Spacer(Modifier.height(10.dp))
   pages.firstOrNull{it.key=="overview"}?.let{item->NavigationDrawerItem(label={Text(item.title,fontWeight=FontWeight.SemiBold)},selected=page==item.key,onClick={page=item.key;scope.launch{drawer.close()}},icon={Icon(pageIcon(item.key),null)},modifier=Modifier.padding(horizontal=12.dp,vertical=2.dp))}
   sections.forEach{section->
    val open=expanded[section.title]==true
    Row(Modifier.fillMaxWidth().clickable{expanded[section.title]=!open}.padding(start=24.dp,end=20.dp,top=18.dp,bottom=10.dp),verticalAlignment=Alignment.CenterVertically){
     Icon(section.icon,null,tint=green,modifier=Modifier.size(19.dp));Spacer(Modifier.width(12.dp))
     Text(section.title,Modifier.weight(1f),color=dark,fontWeight=FontWeight.Bold,style=MaterialTheme.typography.labelLarge)
     Icon(if(open)Icons.Default.ExpandLess else Icons.Default.ExpandMore,if(open)"Collapse" else "Expand",tint=muted)
    }
    if(open)section.pages.forEach{item->NavigationDrawerItem(label={Text(item.title)},selected=page==item.key,onClick={page=item.key;scope.launch{drawer.close()}},icon={Icon(pageIcon(item.key),null)},modifier=Modifier.padding(start=20.dp,end=12.dp,top=1.dp,bottom=1.dp))}
   }
   HorizontalDivider(Modifier.padding(16.dp));NavigationDrawerItem(label={Text("Sign out")},selected=false,onClick=onLogout,icon={Icon(Icons.Default.Logout,null)},modifier=Modifier.padding(horizontal=12.dp))
  }
 }}){
  Scaffold(topBar={TopAppBar(title={Column{Text(selected.title,fontWeight=FontWeight.Bold);Text(selected.subtitle,style=MaterialTheme.typography.labelSmall,color=muted)}},
   navigationIcon={IconButton(onClick={scope.launch{drawer.open()}}){Icon(Icons.Default.Menu,"Open navigation")}},
   actions={IconButton(onClick={refresh++}){Icon(Icons.Default.Refresh,"Refresh")}},colors=TopAppBarDefaults.topAppBarColors(containerColor=Color.White))},
   bottomBar={NavigationBar(containerColor=Color.White){val shortcuts=if(BuildConfig.APP_MODE=="platform")listOf("overview","clients","applications","users") else listOf("overview","buses","devices","live")
    shortcuts.forEach{key->pages.firstOrNull{it.key==key}?.let{item->NavigationBarItem(selected=page==key,onClick={page=key},icon={Icon(pageIcon(key),null)},label={Text(item.title)})}}}}){padding->
   Column(Modifier.fillMaxSize().background(pale).padding(padding)){
    if(needsWorkspace){Column(Modifier.fillMaxWidth().background(Color.White).padding(12.dp)){
     Text("Select company workspace",color=muted,style=MaterialTheme.typography.labelMedium)
     Row(verticalAlignment=Alignment.CenterVertically){OutlinedTextField(workspaceInput,{workspaceInput=it.lowercase()},label={Text("Company code")},singleLine=true,modifier=Modifier.weight(1f))
      Spacer(Modifier.width(8.dp));Button(enabled=workspaceInput.matches(Regex("[a-z][a-z0-9-]{2,39}")),onClick={rows=JSONArray();locations=JSONArray();routes=JSONArray();workspace=workspaceInput;api.selectedWorkspace=workspace}){Text("Open")}}
     Row(Modifier.horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(7.dp)){
      (0 until workspaces.length()).mapNotNull{workspaces.optJSONObject(it)}.filter{it.optString("status")=="active"}.forEach{company->
       FilterChip(selected=workspace==company.optString("code"),onClick={rows=JSONArray();locations=JSONArray();routes=JSONArray();workspace=company.optString("code");workspaceInput=workspace;api.selectedWorkspace=workspace},label={Text(company.optString("name"))})
      }
     }
    }}
    if(loading)LinearProgressIndicator(Modifier.fillMaxWidth())
    if(error.isNotBlank())Card(Modifier.fillMaxWidth().padding(16.dp),colors=CardDefaults.cardColors(containerColor=Color(0xFFFFEDEB))){Text(error,Modifier.padding(16.dp),color=Color(0xFF9C342E))}
    if(needsWorkspace&&workspace.isBlank()){Box(Modifier.fillMaxSize(),contentAlignment=Alignment.Center){Text("Choose an active company to manage its fleet.",color=muted)}}
    else when(page){"overview"->OverviewPanel(objectData,pages,onOpen={page=it});"live"->NativeLivePanel(locations,routes);
     "setup"->CompleteSetupPanel(api,onSaved={refresh++},onExpired=onSessionExpired)
     "downloads"->NativeDownloadsPanel(objectData,api)
     "release-management"->NativeReleaseManagerPanel(objectData,api,onChanged={refresh++},onExpired=onSessionExpired)
     "device-security"->NativeDeviceSecurityPanel(objectData,api,workspace,onChanged={refresh++},onExpired=onSessionExpired)
     "licence","branding","smtp","notifications","announcements"->NativeSettingsPanel(page,objectData,api,permissions,onChanged={refresh++},onExpired=onSessionExpired)
     else->key(workspace){ManageRecordsPanel(selected,rows,api,permissions,offset,objectData,onPrevious={offset=(offset-100).coerceAtLeast(0)},onNext={offset+=100},onChanged={refresh++},onExpired=onSessionExpired)}}
   }
  }
 }
}

private fun pageIcon(key:String)=when(key){
 "overview"->Icons.Default.Dashboard;"setup"->Icons.Default.AddCircle;"clients"->Icons.Default.Business;"applications"->Icons.Default.Assignment
 "users","drivers"->Icons.Default.People;"roles"->Icons.Default.VerifiedUser;"buses"->Icons.Default.DirectionsBus
 "devices","device-history"->Icons.Default.Devices;"routes","stops"->Icons.Default.Route;"live"->Icons.Default.Map
 "trips","announcements","gps","device-events","announcement-history"->Icons.Default.Assessment;"downloads"->Icons.Default.Download;else->Icons.Default.List
}

@Composable private fun OverviewPanel(data:JSONObject?,pages:List<ConsolePage>,onOpen:(String)->Unit){
 val counts=data?.optJSONObject("counts");val insights=data?.optJSONObject("insights")
 LazyColumn(contentPadding=PaddingValues(16.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
  item{Column(Modifier.padding(bottom=4.dp)){Text("Good to see you",color=muted);Text("Your operation at a glance",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.headlineSmall,color=ink)}}
  item{Card(shape=RoundedCornerShape(24.dp),colors=CardDefaults.cardColors(containerColor=dark)){
   Column(Modifier.fillMaxWidth().background(Brush.horizontalGradient(listOf(dark,Color(0xFF087D68)))).padding(22.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Icon(Icons.Default.DirectionsBus,null,tint=Color(0xFFAEECD6),modifier=Modifier.size(30.dp))
    Text("Fleet command center",color=Color.White,fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleLarge)
    Text("Buses, routes and live positions in one secure workspace.",color=Color(0xFFE2F4EC),style=MaterialTheme.typography.bodyMedium)
    if(pages.any{it.key=="live"})TextButton(onClick={onOpen("live")}){Text("Open live map  →",color=Color.White,fontWeight=FontWeight.Bold)}
   }
  }}
  if(counts!=null){items(counts.keys().asSequence().toList().chunked(2)){pair->Row(horizontalArrangement=Arrangement.spacedBy(12.dp)){
   pair.forEach{key->Card(Modifier.weight(1f),shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=Color.White),border=BorderStroke(1.dp,Color(0xFFE2EBE7))){
    Column(Modifier.padding(18.dp)){Text(key.replace('_',' ').replaceFirstChar{it.uppercase()},color=muted,style=MaterialTheme.typography.labelLarge);Spacer(Modifier.height(9.dp));Text(counts.optString(key,"0"),color=dark,style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold)}}}
   if(pair.size==1)Spacer(Modifier.weight(1f))
  }}}
  if(insights!=null){item{Text("Operational signals",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium,color=ink)}
   items(insights.keys().asSequence().toList()){key->Card(colors=CardDefaults.cardColors(containerColor=Color.White)){
    Row(Modifier.fillMaxWidth().padding(17.dp),horizontalArrangement=Arrangement.SpaceBetween){Text(key.replace('_',' ').replaceFirstChar{it.uppercase()},color=muted);Text(insights.optString(key),fontWeight=FontWeight.Bold,color=green)}
   }}}
  item{Text("Open a section",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium,color=ink)}
  items(pages.filter{it.key!="overview"}.take(6)){item->Card(onClick={onOpen(item.key)},colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(18.dp)){
   Row(Modifier.fillMaxWidth().padding(18.dp),verticalAlignment=Alignment.CenterVertically){Icon(pageIcon(item.key),null,tint=green);Spacer(Modifier.width(14.dp));Column(Modifier.weight(1f)){Text(item.title,fontWeight=FontWeight.SemiBold);Text(item.subtitle,color=muted,style=MaterialTheme.typography.bodySmall)};Icon(Icons.Default.ChevronRight,null,tint=muted)}
  }}
 }
}

internal fun rowTitle(row:JSONObject,page:String)=when(page){
 "clients"->row.optString("name");"applications"->row.optString("company_name");"buses"->row.optString("registration")
 "drivers","devices","routes","stops","users","roles"->row.optString("name");"trips"->row.optString("bus_registration","Trip")
 else->row.optString("name",page.replaceFirstChar{it.uppercase()})
}
internal fun rowSubtitle(row:JSONObject,page:String)=when(page){
 "clients"->listOf("code","admin_email").map{row.optString(it)}.filter{it.isNotBlank()&&it!="null"}.joinToString(" · ")
 "applications"->listOf("contact_name","contact_email").map{row.optString(it)}.filter{it.isNotBlank()&&it!="null"}.joinToString(" · ")
 "buses"->listOf("name","route_name","driver_name").map{row.optString(it)}.filter{it.isNotBlank()&&it!="null"}.joinToString(" · ")
 "drivers"->listOf("bus_registration","phone").map{row.optString(it)}.filter{it.isNotBlank()&&it!="null"}.joinToString(" · ")
 "devices"->listOf("serial_number","bus_registration","platform").map{row.optString(it)}.filter{it.isNotBlank()&&it!="null"}.joinToString(" · ")
 "routes"->row.optString("code");"stops"->"${row.optString("latitude")}, ${row.optString("longitude")}";"users"->row.optString("email")
 else->row.optString("status","")
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable private fun RecordListPanel(page:ConsolePage,data:JSONArray){
 var query by remember(page.key){mutableStateOf("")};var details by remember{mutableStateOf<JSONObject?>(null)}
 val records=remember(data,query,page.key){(0 until data.length()).mapNotNull{data.optJSONObject(it)}.filter{query.isBlank()||it.toString().contains(query,true)}}
 Column(Modifier.fillMaxSize()){
  OutlinedTextField(query,{query=it},label={Text("Search ${page.title.lowercase()}")},leadingIcon={Icon(Icons.Default.Search,null)},singleLine=true,modifier=Modifier.fillMaxWidth().padding(horizontal=16.dp,vertical=8.dp))
  Text("${records.size} records",Modifier.padding(horizontal=18.dp,vertical=6.dp),color=muted,style=MaterialTheme.typography.labelMedium)
  LazyColumn(contentPadding=PaddingValues(start=16.dp,end=16.dp,bottom=24.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
   items(records){row->Card(onClick={details=row},shape=RoundedCornerShape(18.dp),colors=CardDefaults.cardColors(containerColor=Color.White)){
    Row(Modifier.fillMaxWidth().padding(17.dp),verticalAlignment=Alignment.CenterVertically){
     Surface(color=Color(0xFFE4F4EC),shape=RoundedCornerShape(12.dp)){Icon(pageIcon(page.key),null,Modifier.padding(10.dp),tint=green)}
     Spacer(Modifier.width(13.dp));Column(Modifier.weight(1f)){Text(rowTitle(row,page.key).ifBlank{"—"},fontWeight=FontWeight.Bold,color=ink,maxLines=1,overflow=TextOverflow.Ellipsis)
      Text(rowSubtitle(row,page.key),color=muted,style=MaterialTheme.typography.bodySmall,maxLines=2,overflow=TextOverflow.Ellipsis)};Icon(Icons.Default.ChevronRight,null,tint=muted)
    }
   }}
   if(records.isEmpty())item{Text(if(query.isBlank())"No ${page.title.lowercase()} available" else "No matching records",Modifier.padding(18.dp),color=muted)}
  }
 }
 details?.let{record->AlertDialog(onDismissRequest={details=null},title={Text(rowTitle(record,page.key).ifBlank{page.title})},text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=380.dp)){
  record.keys().asSequence().filter{it !in setOf("id","created_at","updated_at","deleted_at","password_hash")}.forEach{key->
   val value=record.opt(key);if(value!=null&&value!=JSONObject.NULL&&value.toString().isNotBlank()){
    Text(key.replace('_',' ').replaceFirstChar{it.uppercase()},color=muted,style=MaterialTheme.typography.labelMedium)
    Text(value.toString(),color=ink,style=MaterialTheme.typography.bodyMedium);Spacer(Modifier.height(8.dp))}}
 }},confirmButton={TextButton(onClick={details=null}){Text("Close")}})}
}
