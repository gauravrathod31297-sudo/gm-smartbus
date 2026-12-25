package com.gmsmartbus.console

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private data class Field(val key:String,val title:String,val options:List<String> = emptyList(),val optional:Boolean=false)
private fun editorFields(page:String,edit:Boolean):List<Field> = when(page){
 "buses"->listOf(Field("name","Bus name"),Field("registration","Registration"),Field("capacity","Seats"),Field("status","Status",listOf("active","maintenance","inactive")))
 "drivers"->listOf(Field("name","Driver name"),Field("phone","Phone",optional=true),Field("licence_number","Driving licence"),Field("licence_expires_on","Licence expiry YYYY-MM-DD"),Field("active","Active",listOf("true","false")))
 "devices"->listOf(Field("name","Device name"))+(if(edit)listOf(Field("serial_number","Serial number")) else emptyList())+listOf(Field("platform","Platform",listOf("android","linux","iphone_web")),Field("active","Active",listOf("true","false")))
 "routes"->listOf(Field("name","Route name"),Field("code","Route code"),Field("status","Status",listOf("active","inactive")))
 "stops"->listOf(Field("name","Stop name"),Field("latitude","Latitude"),Field("longitude","Longitude"),Field("name_hi","Hindi name",optional=true),Field("name_mr","Marathi name",optional=true),Field("name_gu","Gujarati name",optional=true),Field("address","Address",optional=true),Field("landmark","Landmark",optional=true),Field("active","Active",listOf("true","false")))
 "clients"->if(edit)listOf(Field("name","Company name"),Field("admin_email","Admin email")) else listOf(Field("name","Company name"),Field("code","Workspace code"),Field("admin_email","Admin email"))
 "users"->if(edit)listOf(Field("name","Name"),Field("role_id","Role ID"),Field("active","Active",listOf("true","false"))) else listOf(Field("name","Name"),Field("email","Email"),Field("role_id","Role ID"))
 "roles"->listOf(Field("name","Role name"),Field("permissions","Permissions"))
 else->emptyList()
}
private fun permission(page:String)=when(page){
 "buses","drivers","devices"->"fleet.write"
 "routes","stops"->"routes.write"
 "clients","applications"->"clients.write"
 "users"->"users.write"
 "roles"->"roles.write"
 else->""
}
private fun resource(page:String,id:String="")=(if(page in setOf("buses","drivers","devices"))"/fleet/" else "/")+page+(if(id.isBlank())"" else "/"+id)
private fun jsonRows(data:JSONArray)=(0 until data.length()).mapNotNull{data.optJSONObject(it)}
private fun deviceWarnings(row:JSONObject):List<String>{
 if(!row.optBoolean("active",true))return emptyList()
 val warnings=mutableListOf<String>()
 if(row.optString("connection_status")=="offline")warnings+="Offline"
 val lastGps=row.optString("last_gps_at")
 val age=runCatching{java.time.Duration.between(java.time.Instant.parse(lastGps),java.time.Instant.now()).seconds}.getOrNull()
 if(row.has("open_trip_id")&&!row.isNull("open_trip_id")&&(age==null||age>120))warnings+="Trip GPS stale"
 if(row.optString("announcement_test_status")=="failed")warnings+="Announcement test failed"
 return warnings
}
private fun recordBody(page:String,row:JSONObject):JSONObject=JSONObject().apply{
 editorFields(page,true).forEach{field->if(row.has(field.key)&&!row.isNull(field.key))put(field.key,row.get(field.key))}
}

@Composable internal fun ManageRecordsPanel(page:ConsolePage,data:JSONArray,api:NativeApi,permissions:Set<String>,offset:Int,analytics:JSONObject?,onPrevious:()->Unit,onNext:()->Unit,onChanged:()->Unit,onExpired:()->Unit){
 val scope=rememberCoroutineScope();val context=LocalContext.current;val rows=remember(data){jsonRows(data)}
 val writable=permission(page.key) in permissions
 var query by remember(page.key){mutableStateOf("")}
 var selected by remember(page.key,offset){mutableStateOf(emptySet<String>())}
 var editing by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var details by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var pending by remember(page.key){mutableStateOf("")}
 var target by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var pairing by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var assignment by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var busRoute by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var clientLicence by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var clientReset by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var routeManager by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var busy by remember{mutableStateOf(false)}
 var message by remember{mutableStateOf("")};var error by remember{mutableStateOf("")}
 var csvText by remember(page.key){mutableStateOf("")};var csvPreview by remember(page.key){mutableStateOf<JSONObject?>(null)}
 var exportText by remember(page.key){mutableStateOf("")}
 val csvSaver=rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")){uri->
  if(uri!=null&&exportText.isNotBlank())scope.launch{try{
   withContext(Dispatchers.IO){context.contentResolver.openOutputStream(uri)?.use{it.write(exportText.toByteArray(Charsets.UTF_8))}?:throw IllegalStateException("Cannot save CSV")}
   message="CSV saved"
  }catch(e:Exception){error=e.message?:"Cannot save CSV"}finally{exportText=""}}
 }
 val csvPicker=rememberLauncherForActivityResult(ActivityResultContracts.GetContent()){uri->
  if(uri!=null)scope.launch{try{
   val bytes=withContext(Dispatchers.IO){context.contentResolver.openInputStream(uri)?.use{it.readBytes()}?:throw IllegalStateException("Cannot open CSV")}
   if(bytes.size>131072)error="CSV must be at most 128 KB" else{csvText=String(bytes,Charsets.UTF_8);csvPreview=null;error=""}
  }catch(e:Exception){error=e.message?:"Cannot read CSV"}}
 }
 val shown=remember(rows,query){rows.filter{query.isBlank()||it.toString().contains(query,true)}}
 fun execute(success:String,operation:()->JSONObject){
  scope.launch{busy=true;error="";message=""
   try{val result=withContext(Dispatchers.IO){operation()};if(success=="pair")pairing=result else message=success;onChanged()}
   catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Request failed"}
   catch(e:Exception){error=e.message?:"Request failed"}finally{busy=false}
  }
 }
 Column(Modifier.fillMaxSize()){
  if(message.isNotBlank())Text(message,Modifier.fillMaxWidth().background(Color(0xFFE4F4EC)).padding(12.dp),color=green)
  if(error.isNotBlank())Text(error,Modifier.fillMaxWidth().background(Color(0xFFFFEDEB)).padding(12.dp),color=Color(0xFF9C342E))
  if(page.key in setOf("buses","drivers","devices")&&analytics!=null){
   val values=when(page.key){
    "buses"->listOf("Total" to analytics.optInt("total"),"Ready" to analytics.optInt("ready"),"On trip" to analytics.optInt("trips_running"),"Online" to analytics.optInt("online"))
    "drivers"->analytics.optJSONObject("drivers")?.let{listOf("Total" to it.optInt("total"),"Available" to it.optInt("available"),"Assigned" to it.optInt("assigned"),"Expiring" to it.optInt("expiring_soon"))}?:emptyList()
    else->analytics.optJSONObject("devices")?.let{listOf("Total" to it.optInt("total"),"Online" to it.optInt("online"),"GPS fresh" to it.optInt("gps_recent"),"Assigned" to it.optInt("assigned"))}?:emptyList()
   }
   Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(horizontal=14.dp,vertical=6.dp),horizontalArrangement=Arrangement.spacedBy(8.dp)){
    values.forEach{(label,value)->Card(colors=CardDefaults.cardColors(containerColor=Color.White)){
     Column(Modifier.width(104.dp).padding(12.dp)){Text(value.toString(),color=dark,fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleLarge);Text(label,color=muted,style=MaterialTheme.typography.labelSmall)}
    }}
   }
  }
  if(page.key=="devices"&&rows.isNotEmpty()){
   val attention=rows.count{deviceWarnings(it).isNotEmpty()}
   Text(if(attention>0)"$attention device${if(attention==1)"" else "s"} need attention on this page" else "No active device alerts on this page",
    Modifier.fillMaxWidth().padding(horizontal=14.dp,vertical=8.dp).background(if(attention>0)Color(0xFFFFF4DE) else Color(0xFFE7F4EF)).padding(12.dp),
    color=if(attention>0)Color(0xFF8B5700) else green,fontWeight=FontWeight.SemiBold)
  }
  Row(Modifier.fillMaxWidth().padding(14.dp),verticalAlignment=Alignment.CenterVertically){
   OutlinedTextField(query,{query=it},label={Text("Search this page")},singleLine=true,leadingIcon={Icon(Icons.Default.Search,null)},modifier=Modifier.weight(1f))
   if(writable&&editorFields(page.key,false).isNotEmpty()){Spacer(Modifier.width(8.dp));FilledIconButton(onClick={editing=JSONObject()}){Icon(Icons.Default.Add,"Add")}}
  }
  if(writable&&shown.isNotEmpty()&&page.key in setOf("buses","drivers","devices","routes","stops","users","clients","roles")){
   Row(Modifier.fillMaxWidth().padding(horizontal=16.dp),verticalAlignment=Alignment.CenterVertically){
    val selectable=shown.filter{page.key!="roles"||!it.optBoolean("system")}
    Checkbox(selectable.isNotEmpty()&&selectable.all{it.optString("id") in selected},{all->selected=if(all)selected+selectable.map{it.optString("id")} else selected-selectable.map{it.optString("id")}.toSet()})
    Text("Select all shown · "+selected.size+" selected",Modifier.weight(1f),style=MaterialTheme.typography.labelMedium)
    if(selected.isNotEmpty())TextButton(onClick={pending="delete"}){Text(if(page.key=="clients")"Suspend" else "Delete")}
   }
  }
  if(page.key=="sessions")OutlinedButton(onClick={target=JSONObject();pending="revoke-sessions"},modifier=Modifier.padding(horizontal=16.dp)){Text("Sign out other sessions")}
  if(page.key in setOf("gps","device-events")&&"reports.export" in permissions)OutlinedButton(
   onClick={scope.launch{busy=true;error="";try{
    val path=if(page.key=="gps")"/reports/gps.csv" else "/reports/device-events.csv"
    exportText=withContext(Dispatchers.IO){api.getText(path)}
    csvSaver.launch("gm-smartbus-${page.key}.csv")
   }catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Export failed"}
    catch(e:Exception){error=e.message?:"Export failed"}finally{busy=false}}},
   enabled=!busy,modifier=Modifier.padding(horizontal=16.dp)){Icon(Icons.Default.Download,null);Spacer(Modifier.width(6.dp));Text("Export CSV")}
  if(page.key=="stops")Card(Modifier.fillMaxWidth().padding(horizontal=14.dp),colors=CardDefaults.cardColors(containerColor=Color.White)){
   Column(Modifier.padding(14.dp),verticalArrangement=Arrangement.spacedBy(7.dp)){
    Text("Stop CSV",fontWeight=FontWeight.Bold)
    Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
     OutlinedButton(onClick={exportText=stopSampleCsv();csvSaver.launch("gm-smartbus-stops-sample.csv")}){Text("Sample CSV")}
     OutlinedButton(onClick={scope.launch{busy=true;error="";try{
      val all=mutableListOf<JSONObject>();var pageOffset=0
      while(pageOffset<=5000){
       val batch=withContext(Dispatchers.IO){api.getArray("/stops?limit=100&offset=$pageOffset")}
       for(index in 0 until batch.length())batch.optJSONObject(index)?.let{all.add(it)}
       if(batch.length()<100)break
       pageOffset+=100
      }
      if(all.size>5000)throw IllegalStateException("Export limit is 5000 stops")
      exportText=stopsCsv(all);csvSaver.launch("gm-smartbus-stops.csv")
     }catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Export failed"}
      catch(e:Exception){error=e.message?:"Export failed"}finally{busy=false}}},enabled=!busy){Text("Export stops")}
    }
    if(writable){Text("Import stops from CSV",fontWeight=FontWeight.Bold)
    Text("Required columns: name,latitude,longitude. Up to 200 stops; preview before importing.",color=muted,style=MaterialTheme.typography.bodySmall)
    OutlinedButton(onClick={csvPicker.launch("text/*")}){Text("Choose CSV")}
    if(csvText.isNotBlank()){Text("CSV selected · "+csvText.length+" characters",color=muted)
     OutlinedButton(onClick={scope.launch{busy=true;error="";try{
      csvPreview=withContext(Dispatchers.IO){api.mutate("/stops/import","POST",JSONObject().put("csv_text",csvText).put("preview",true))}
     }catch(e:Exception){error=e.message?:"CSV preview failed"}finally{busy=false}}},enabled=!busy){Text("Preview CSV")}
     csvPreview?.let{preview->Text(preview.optInt("count").toString()+" stops ready")
      Button(onClick={scope.launch{busy=true;error="";try{
       withContext(Dispatchers.IO){api.mutate("/stops/import","POST",JSONObject().put("csv_text",csvText).put("preview",false))}
       csvText="";csvPreview=null;message="Imported stops";onChanged()
      }catch(e:Exception){error=e.message?:"CSV import failed"}finally{busy=false}}},enabled=!busy){Text("Import stops")}
     }
    }}
   }
  }
  if(page.path?.contains("limit=100")==true)Row(Modifier.fillMaxWidth().padding(horizontal=16.dp),verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.SpaceBetween){
   Text("Page "+(offset/100+1),color=muted,style=MaterialTheme.typography.labelMedium)
   Row{TextButton(onClick=onPrevious,enabled=offset>0){Text("Previous")};TextButton(onClick=onNext,enabled=rows.size>=100){Text("Next")}}
  }
  LazyColumn(contentPadding=PaddingValues(14.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
   items(shown,key={it.optString("id",it.toString())}){row->
    val id=row.optString("id")
    Card(shape=RoundedCornerShape(20.dp),colors=CardDefaults.cardColors(containerColor=Color.White),border=androidx.compose.foundation.BorderStroke(1.dp,Color(0xFFE2EBE7)),elevation=CardDefaults.cardElevation(defaultElevation=1.dp)){
     Column(Modifier.fillMaxWidth().padding(12.dp)){
      Row(verticalAlignment=Alignment.CenterVertically){
       if(writable&&page.key in setOf("buses","drivers","devices","routes","stops","users","clients","roles")&&!row.optBoolean("system"))Checkbox(id in selected,{selected=if(it)selected+id else selected-id})
       Column(Modifier.weight(1f).clickable{details=row}){
        Text(rowTitle(row,page.key).ifBlank{"—"},fontWeight=FontWeight.Bold,maxLines=1,overflow=TextOverflow.Ellipsis,color=ink)
        Text(rowSubtitle(row,page.key),color=muted,style=MaterialTheme.typography.bodySmall,maxLines=2,overflow=TextOverflow.Ellipsis)
        if(page.key=="devices"){
         Text("Connection: "+row.optString("connection_status","unknown")+" · GPS: "+(if(row.optString("last_gps_at").isBlank())"No fix" else "Recorded"),color=muted,style=MaterialTheme.typography.bodySmall)
         deviceWarnings(row).takeIf{it.isNotEmpty()}?.let{Text(it.joinToString(" · "),color=Color(0xFF8B5700),style=MaterialTheme.typography.bodySmall,fontWeight=FontWeight.Bold)}
        }
       }
       IconButton(onClick={details=row}){Icon(Icons.Default.Info,"Details")}
      }
      if(writable)Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.End){
       if(editorFields(page.key,true).isNotEmpty()&&!(page.key=="roles"&&row.optBoolean("system")))IconButton(onClick={editing=row},enabled=!busy){Icon(Icons.Default.Edit,"Edit")}
       if(page.key in setOf("clients","users","drivers","devices","routes","stops")){
        val active=when(page.key){"clients","routes"->row.optString("status")=="active";else->row.optBoolean("active",true)}
        IconButton(onClick={target=row;pending=if(active)"deactivate" else "activate"},enabled=!busy){Icon(if(active)Icons.Default.ToggleOff else Icons.Default.ToggleOn,if(active)"Deactivate" else "Activate")}
       }
       if(page.key=="devices"){
        IconButton(onClick={target=row;pending="pair"},enabled=!busy){Icon(Icons.Default.Key,"Pair")}
        IconButton(onClick={target=row;pending="revoke"},enabled=!busy){Icon(Icons.Default.Lock,"Revoke")}
        if("announcements.write" in permissions)IconButton(onClick={target=row;pending="test-announcement"},enabled=!busy){Icon(Icons.Default.VolumeUp,"Test announcement")}
       }
       if(page.key=="clients")IconButton(onClick={clientLicence=row},enabled=!busy){Icon(Icons.Default.VerifiedUser,"Manage licence")}
       if(page.key=="clients")IconButton(onClick={clientReset=row},enabled=!busy){Icon(Icons.Default.Email,"Reset client administrator")}
       if(page.key=="buses")IconButton(onClick={assignment=row},enabled=!busy){Icon(Icons.Default.Link,"Assignment")}
       if(page.key=="buses")IconButton(onClick={busRoute=row},enabled=!busy){Icon(Icons.Default.Route,"Route")}
       if(page.key=="routes")IconButton(onClick={routeManager=row},enabled=!busy){Icon(Icons.Default.Place,"Manage stops")}
       if(page.key=="users")IconButton(onClick={target=row;pending="reset"},enabled=!busy){Icon(Icons.Default.Email,"Reset password")}
       if(page.key=="applications"&&row.optString("status")=="pending"){
        IconButton(onClick={target=row;pending="approve"},enabled=!busy){Icon(Icons.Default.Check,"Approve")}
        IconButton(onClick={target=row;pending="reject"},enabled=!busy){Icon(Icons.Default.Close,"Reject")}
       }
       if(page.key in setOf("buses","drivers","devices","routes","stops","users","roles")&&!(page.key=="roles"&&row.optBoolean("system")))IconButton(onClick={selected=setOf(id);pending="delete"},enabled=!busy){Icon(Icons.Default.Delete,"Delete")}
      }
     }
    }
   }
   if(shown.isEmpty())item{Text(if(query.isBlank())"No records" else "No matches",Modifier.padding(18.dp),color=muted)}
  }
 }
 editing?.let{row->RecordEditor(page.key,row,api,onClose={editing=null},onExpired=onExpired,onSave={body->
  val id=row.optString("id");val path=if(page.key=="users"&&id.isBlank())"/invitations" else resource(page.key,id)
  execute("Saved"){api.mutate(path,if(id.isBlank())"POST" else if(page.key in setOf("clients","users","roles"))"PATCH" else "PUT",body)}
  editing=null
 })}
 details?.let{row->AlertDialog(onDismissRequest={details=null},title={Text(rowTitle(row,page.key).ifBlank{page.title})},
  text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=380.dp)){row.keys().asSequence().filter{it !in setOf("id","password_hash")}.forEach{key->
   if(!row.isNull(key)){Text(key.replace('_',' '),color=muted,style=MaterialTheme.typography.labelSmall);Text(row.optString(key));Spacer(Modifier.height(7.dp))}
  }}},confirmButton={TextButton(onClick={details=null}){Text("Close")}})}
 if(pending.isNotBlank()){val action=pending;val row=target;val ids=selected.toList()
  AlertDialog(onDismissRequest={pending="";target=null},title={Text(action.replaceFirstChar{it.uppercase()}+"?")},
   text={Text(when(action){"delete"->"Selected records: "+ids.size+". The server protects records with assignment or trip history.";"pair"->"A one-time code will replace previous device access.";"deactivate"->"Active assignments may need to be removed first.";"approve"->"Approval starts a new company database.";"reset"->"A reset code will be emailed.";"test-announcement"->"The device must be activated and online. A test command will be queued.";"revoke-sessions"->"Other sessions for this account will be signed out.";else->"Confirm this action."})},
   confirmButton={TextButton(enabled=!busy,onClick={pending="";target=null;execute(if(action=="pair")"pair" else "Action completed"){
    val id=row?.optString("id").orEmpty()
    when(action){
     "delete"->when(page.key){
      "buses","drivers","devices"->api.mutate("/fleet/bulk-delete","POST",JSONObject().put("kind",page.key).put("ids",JSONArray(ids)))
      "routes","stops"->api.mutate("/routes-and-stops/bulk-delete","POST",JSONObject().put("kind",page.key).put("ids",JSONArray(ids)))
       "users","roles"->{ids.forEach{api.mutate(resource(page.key,it),"DELETE")};JSONObject()}
      "clients"->{ids.forEach{api.mutate("/clients/"+it+"/status","PATCH",JSONObject().put("status","suspended"))};JSONObject()}
      else->JSONObject()
     }
     "activate","deactivate"->{
      val value=action=="activate"
      when(page.key){
       "clients"->api.mutate("/clients/"+id+"/status","PATCH",JSONObject().put("status",if(value)"active" else "suspended"))
       "users"->api.mutate("/users/"+id,"PATCH",JSONObject().put("name",row!!.optString("name")).put("role_id",row.optString("role_id")).put("active",value))
       "drivers","devices","stops"->api.mutate(resource(page.key,id),"PUT",recordBody(page.key,row!!).put("active",value))
       "routes"->api.mutate("/routes/"+id,"PUT",recordBody("routes",row!!).put("status",if(value)"active" else "inactive"))
       else->JSONObject()
      }
     }
     "pair"->api.mutate("/fleet/devices/"+id+"/activation","POST")
     "revoke"->api.mutate("/fleet/devices/"+id+"/revoke","POST")
     "reset"->api.mutate("/users/"+id+"/reset","POST")
     "test-announcement"->api.mutate("/fleet/devices/"+id+"/announcement-test","POST")
     "revoke-sessions"->api.mutate("/sessions/revoke-others","POST")
     "approve","reject"->api.mutate("/applications/"+id+"/"+action,"POST")
     else->JSONObject()
    }
   };selected=emptySet()}){Text("Confirm")}},
   dismissButton={TextButton(onClick={pending="";target=null}){Text("Cancel")}})
 }
 pairing?.let{code->AlertDialog(onDismissRequest={pairing=null},title={Text("Pairing code")},
  text={Column{Text("Use once before expiry.");Text(code.optString("activation_code"),style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold);Text("Device: "+code.optString("device_id"));Text("Workspace: "+code.optString("workspace"));Text("Expires: "+code.optString("expires_at"))}},
  confirmButton={TextButton(onClick={pairing=null}){Text("Done")}})}
 assignment?.let{bus->BusAssignmentDialog(bus,api,onClose={assignment=null},onSaved={assignment=null;onChanged()})}
 busRoute?.let{bus->BusRouteDialog(bus,api,onClose={busRoute=null},onSaved={busRoute=null;onChanged()})}
 clientLicence?.let{client->ClientLicenceDialog(client,api,onClose={clientLicence=null},onSaved={clientLicence=null;onChanged()})}
 clientReset?.let{client->ClientAdminResetDialog(client,api,onClose={clientReset=null})}
 routeManager?.let{route->RouteStopsDialog(route,api,onClose={routeManager=null},onSaved={onChanged()})}
}

@Composable private fun RecordEditor(page:String,row:JSONObject,api:NativeApi,onClose:()->Unit,onExpired:()->Unit,onSave:(JSONObject)->Unit){
 val scope=rememberCoroutineScope()
 val edit=row.optString("id").isNotBlank();val fields=remember(page,edit){editorFields(page,edit)}
 val values=remember(page,row){mutableStateMapOf<String,String>().apply{fields.forEach{field->
  put(field.key,when(field.key){"active"->row.optString(field.key,"true");"status"->row.optString(field.key,"active");"capacity"->row.optString(field.key,"40");"platform"->row.optString(field.key,"android");"permissions"->row.optJSONArray("permissions")?.let{array->(0 until array.length()).map(array::getString).joinToString(",")}.orEmpty();else->row.optString(field.key,"")})
 }}}
 var roles by remember{mutableStateOf(JSONArray())}
 var permissions by remember{mutableStateOf(emptyList<String>())}
 var mapLink by remember{mutableStateOf("")};var placeQuery by remember{mutableStateOf("")}
 var placeResults by remember{mutableStateOf(JSONArray())};var lookupError by remember{mutableStateOf("")}
 val context=LocalContext.current
 var locationMode by remember(page,row){mutableStateOf(if(edit)"Manual" else "Search map")}
 var locationInfo by remember{mutableStateOf("")};var pinOpen by remember{mutableStateOf(false)}
 fun useCurrentLocation(){scope.launch{lookupError="";locationInfo="Finding your location…"
  try{val found=currentStopLocation(context)
   values["latitude"]="%.7f".format(java.util.Locale.US,found.latitude)
   values["longitude"]="%.7f".format(java.util.Locale.US,found.longitude)
   locationInfo="GPS accuracy ±${found.accuracy.toInt()} m"+(if(found.accuracy>100)" · Please verify the pin before saving" else "")
  }catch(e:Exception){locationInfo="";lookupError=e.message?:"Location unavailable"}
 }}
 val locationPermission=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){grants->
  if(grants.values.any{it})useCurrentLocation() else lookupError="Location permission denied. Use map search or manual coordinates."
 }
 LaunchedEffect(page){if(page=="users")runCatching{withContext(Dispatchers.IO){api.getArray("/roles/assignable")}}.onSuccess{roles=it}}
 LaunchedEffect(page){if(page=="roles")runCatching{withContext(Dispatchers.IO){api.getArray("/permissions")}}.onSuccess{permissions=(0 until it.length()).map(it::getString)}}
 AlertDialog(onDismissRequest=onClose,title={Text((if(edit)"Edit " else "Add ")+page.removeSuffix("s"))},
  text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=490.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
   if(page=="stops"){
    Text("Stop location",style=MaterialTheme.typography.titleSmall,fontWeight=FontWeight.Bold)
    FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp),verticalArrangement=Arrangement.spacedBy(0.dp)){
     listOf("Search map","Maps link","My location","Pin on map","Manual").forEach{mode->
      FilterChip(selected=locationMode==mode,onClick={locationMode=mode;lookupError=""},label={Text(mode)})
     }
    }
    when(locationMode){
     "Maps link"->{OutlinedTextField(mapLink,{mapLink=it},label={Text("Google Maps share link")},singleLine=true,modifier=Modifier.fillMaxWidth())
      OutlinedButton(enabled=mapLink.startsWith("https://"),onClick={scope.launch{lookupError=""
       try{val found=withContext(Dispatchers.IO){api.getObject("/stops/resolve-link?link="+java.net.URLEncoder.encode(mapLink,"UTF-8"))}
        values["latitude"]=found.optString("latitude");values["longitude"]=found.optString("longitude");locationInfo="Location set from Maps link"}
       catch(e:ApiError){if(e.status==401)onExpired() else lookupError=e.message?:"Link could not be resolved"}
       catch(e:Exception){lookupError=e.message?:"Link could not be resolved"}
      }}){Text("Use map link")}}
     "Search map"->{OutlinedTextField(placeQuery,{placeQuery=it},label={Text("Search a place or landmark")},singleLine=true,modifier=Modifier.fillMaxWidth())
      OutlinedButton(enabled=placeQuery.trim().length>=3,onClick={scope.launch{lookupError=""
       try{placeResults=withContext(Dispatchers.IO){api.getArray("/stops/map-search?q="+java.net.URLEncoder.encode(placeQuery.trim(),"UTF-8"))}}
       catch(e:ApiError){if(e.status==401)onExpired() else lookupError=e.message?:"Search unavailable"}
       catch(e:Exception){lookupError=e.message?:"Search unavailable"}
      }}){Text("Search places")}
      jsonRows(placeResults).forEach{place->TextButton(onClick={
       values["name"]=place.optString("name");values["latitude"]=place.optString("latitude");values["longitude"]=place.optString("longitude");values["address"]=place.optString("address");placeResults=JSONArray();locationInfo="Place selected · verify the coordinates"
      }){Text(place.optString("name")+" · "+place.optString("address"))}}}
     "My location"->{Text("Use the phone's current position for this stop. Precise location works best outdoors.",color=muted,style=MaterialTheme.typography.bodySmall)
      OutlinedButton(onClick={if(context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED||context.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED)useCurrentLocation() else locationPermission.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION,Manifest.permission.ACCESS_COARSE_LOCATION))}){Text("Use my location")}}
     "Pin on map"->{Text("Tap a position on the street map, then confirm the pin.",color=muted,style=MaterialTheme.typography.bodySmall)
      OutlinedButton(onClick={pinOpen=true}){Text("Open map picker")}}
    }
    if(values["latitude"].orEmpty().isNotBlank()&&values["longitude"].orEmpty().isNotBlank())Text("Selected: ${values["latitude"]}, ${values["longitude"]}",color=green,style=MaterialTheme.typography.bodySmall)
    if(locationInfo.isNotBlank())Text(locationInfo,color=muted,style=MaterialTheme.typography.bodySmall)
    if(lookupError.isNotBlank())Text(lookupError,color=MaterialTheme.colorScheme.error)
   }
   fields.filter{page!="stops"||locationMode=="Manual"||it.key !in setOf("latitude","longitude")}.forEach{field->
    val options=if(field.key=="role_id")jsonRows(roles).map{it.optString("id") to it.optString("name")} else field.options.map{it to it}
    if(field.key=="permissions"){
     Text("Permissions",color=muted,style=MaterialTheme.typography.labelMedium)
     permissions.forEach{item->val checked=item in values[field.key].orEmpty().split(",")
      Row(verticalAlignment=Alignment.CenterVertically){Checkbox(checked,{enabled->values[field.key]=(values[field.key].orEmpty().split(",").filter(String::isNotBlank).toSet().let{if(enabled)it+item else it-item}).joinToString(",")});Text(item)}}
    }else if(options.isNotEmpty()){Text(field.title,color=muted,style=MaterialTheme.typography.labelMedium)
     options.forEach{option->Row(verticalAlignment=Alignment.CenterVertically){RadioButton(values[field.key]==option.first,{values[field.key]=option.first});Text(option.second,Modifier.clickable{values[field.key]=option.first})}}
    }else OutlinedTextField(values[field.key].orEmpty(),{values[field.key]=it},label={Text(field.title)},singleLine=true,modifier=Modifier.fillMaxWidth())
   }
   if(page=="devices"&&!edit)Text("A random 10-digit serial is generated automatically.",color=muted)
   if(page=="users"&&!edit)Text("An invitation email lets the user set a password.",color=muted)
  }},
  confirmButton={TextButton(enabled=fields.filter{!it.optional}.all{!values[it.key].isNullOrBlank()},onClick={
   val body=JSONObject();fields.forEach{field->val value=values[field.key].orEmpty().trim()
    when{field.key=="active"->body.put(field.key,value=="true");field.key=="capacity"->body.put(field.key,value.toIntOrNull()?:value)
     field.key in setOf("latitude","longitude")->body.put(field.key,value.toDoubleOrNull()?:value)
     field.key=="permissions"->body.put(field.key,JSONArray(value.split(",").filter(String::isNotBlank)))
     field.optional&&value.isBlank()->{};else->body.put(field.key,value)}
   };onSave(body)
  }){Text("Save")}},dismissButton={TextButton(onClick=onClose){Text("Cancel")}})
 if(pinOpen)StopPinDialog(values["latitude"]?.toDoubleOrNull(),values["longitude"]?.toDoubleOrNull(),onClose={pinOpen=false},onPick={lat,lon->
  values["latitude"]="%.7f".format(java.util.Locale.US,lat);values["longitude"]="%.7f".format(java.util.Locale.US,lon);locationInfo="Location set from map pin"
 })
}

@Composable private fun BusAssignmentDialog(bus:JSONObject,api:NativeApi,onClose:()->Unit,onSaved:()->Unit){
 val scope=rememberCoroutineScope();var drivers by remember{mutableStateOf(JSONArray())};var devices by remember{mutableStateOf(JSONArray())}
 var driver by remember{mutableStateOf(bus.optString("driver_id").takeUnless{it=="null"}.orEmpty())}
 var device by remember{mutableStateOf(bus.optString("device_id").takeUnless{it=="null"}.orEmpty())}
 var error by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)}
 LaunchedEffect(Unit){try{withContext(Dispatchers.IO){drivers=api.getArray("/fleet/drivers?limit=100");devices=api.getArray("/fleet/devices?limit=100")}}catch(e:Exception){error=e.message?:"Unable to load resources"}}
 AlertDialog(onDismissRequest=onClose,title={Text("Assign "+bus.optString("registration"))},
  text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=470.dp)){
   Text("Driver",fontWeight=FontWeight.Bold);Row(verticalAlignment=Alignment.CenterVertically){RadioButton(driver=="",{driver=""});Text("No driver")}
   jsonRows(drivers).filter{it.optBoolean("active")&&!it.optBoolean("licence_expired")&&(it.isNull("bus_id")||it.optString("bus_id")==bus.optString("id"))}.forEach{item->
    Row(verticalAlignment=Alignment.CenterVertically){RadioButton(driver==item.optString("id"),{driver=item.optString("id")});Text(item.optString("name"))}}
   Spacer(Modifier.height(12.dp));Text("Device",fontWeight=FontWeight.Bold)
   Row(verticalAlignment=Alignment.CenterVertically){RadioButton(device=="",{device=""});Text("No device")}
   jsonRows(devices).filter{it.optBoolean("active")&&(it.isNull("bus_id")||it.optString("bus_id")==bus.optString("id"))}.forEach{item->
    Row(verticalAlignment=Alignment.CenterVertically){RadioButton(device==item.optString("id"),{device=item.optString("id")});Text(item.optString("name")+" · "+item.optString("serial_number"))}}
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  }},
  confirmButton={TextButton(enabled=!busy,onClick={scope.launch{busy=true;error=""
   try{withContext(Dispatchers.IO){api.mutate("/fleet/buses/"+bus.optString("id")+"/assignment","PUT",
    JSONObject().put("driver_id",driver.ifBlank{JSONObject.NULL}).put("device_id",device.ifBlank{JSONObject.NULL}))};onSaved()}
   catch(e:Exception){error=e.message?:"Assignment failed"}finally{busy=false}
  }}){Text("Save")}},dismissButton={TextButton(onClick=onClose){Text("Cancel")}})
}
