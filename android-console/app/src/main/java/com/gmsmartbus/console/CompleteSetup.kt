package com.gmsmartbus.console

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private data class DraftStop(val name:String="",val latitude:String="",val longitude:String="",val mode:String="Search map",val link:String="",val query:String="")

@Composable internal fun CompleteSetupPanel(api:NativeApi,onSaved:()->Unit,onExpired:()->Unit){
 val scope=rememberCoroutineScope()
 val context=LocalContext.current
 val fields=remember{mutableStateMapOf(
  "bus_name" to "","registration" to "","capacity" to "40","driver_name" to "","phone" to "",
  "licence_number" to "","licence_expires_on" to "","device_name" to "","platform" to "android",
  "route_name" to "","route_code" to ""
 )}
 val stops=remember{mutableStateListOf(DraftStop(),DraftStop())}
 var busy by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")};var result by remember{mutableStateOf<JSONObject?>(null)}
 var pinIndex by remember{mutableIntStateOf(-1)};var locationIndex by remember{mutableIntStateOf(-1)}
 var searchIndex by remember{mutableIntStateOf(-1)};var places by remember{mutableStateOf(JSONArray())}
 var locationInfo by remember{mutableStateOf("")}
 fun useLocation(index:Int){scope.launch{error="";locationInfo="Finding your location…"
  try{val found=currentStopLocation(context);if(index in stops.indices){stops[index]=stops[index].copy(
   latitude="%.7f".format(java.util.Locale.US,found.latitude),longitude="%.7f".format(java.util.Locale.US,found.longitude))
   locationInfo="GPS accuracy ±${found.accuracy.toInt()} m"+(if(found.accuracy>100)" · verify the pin before saving" else "")}
  }catch(e:Exception){locationInfo="";error=e.message?:"Location unavailable"}
 }}
 val locationPermission=rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()){grants->
  if(grants.values.any{it}&&locationIndex in stops.indices)useLocation(locationIndex)
  else error="Location permission denied. Search the map or enter coordinates."
 }
 Column(Modifier.fillMaxSize().background(pale).verticalScroll(rememberScrollState()).padding(16.dp),verticalArrangement=Arrangement.spacedBy(14.dp)){
  Text("Set up an entire bus",style=MaterialTheme.typography.headlineSmall,fontWeight=FontWeight.Bold)
  Text("Create the bus, driver, device, route and ordered stops in one transaction. Return stops reverse automatically.",color=muted)
  result?.let{created->Card(colors=CardDefaults.cardColors(containerColor=Color(0xFFE4F4EC)),shape=RoundedCornerShape(18.dp)){
   Column(Modifier.padding(18.dp)){Text("Setup completed",fontWeight=FontWeight.Bold,color=green);Text("Device serial: "+created.optString("device_serial_number"))
    Text("One-time activation code: "+created.optString("activation_code"),style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold)
    Text("Workspace: "+created.optString("workspace"));Text("Device ID: "+created.optString("device_id"));Text("Expires: "+created.optString("expires_at"))}
  }}
  @Composable fun field(key:String,title:String){
   OutlinedTextField(fields[key].orEmpty(),{fields[key]=it},label={Text(title)},singleLine=true,modifier=Modifier.fillMaxWidth())
  }
  Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(20.dp)){
   Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text("1 · Bus",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium)
    field("bus_name","Bus name");field("registration","Registration");field("capacity","Seats")
   }
  }
  Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(20.dp)){
   Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text("2 · Driver",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium)
    field("driver_name","Driver name");field("phone","Phone (optional)")
    field("licence_number","Driving licence number");field("licence_expires_on","Licence expiry YYYY-MM-DD")
   }
  }
  Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(20.dp)){
   Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text("3 · Device",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium)
    field("device_name","Device name")
    listOf("android","linux","iphone_web").forEach{platform->Row{
     RadioButton(fields["platform"]==platform,{fields["platform"]=platform});Text(platform,Modifier.clickable{fields["platform"]=platform}.padding(top=12.dp))
    }}
    Text("A unique numeric serial and one-time activation code are created automatically.",color=muted,style=MaterialTheme.typography.bodySmall)
   }
  }
  Card(colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(20.dp)){
   Column(Modifier.padding(18.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    Text("4 · Route and stops",fontWeight=FontWeight.Bold,style=MaterialTheme.typography.titleMedium)
    field("route_name","Route name");field("route_code","Route code")
    stops.forEachIndexed{index,stop->
     HorizontalDivider();Text("Stop "+(index+1),fontWeight=FontWeight.SemiBold)
     OutlinedTextField(stop.name,{stops[index]=stop.copy(name=it)},label={Text("Stop name")},singleLine=true,modifier=Modifier.fillMaxWidth())
     FlowRow(horizontalArrangement=Arrangement.spacedBy(6.dp)){
      listOf("Search map","Maps link","My location","Pin on map","Manual").forEach{mode->FilterChip(selected=stop.mode==mode,onClick={stops[index]=stop.copy(mode=mode);error=""},label={Text(mode)})}
     }
     when(stop.mode){
      "Search map"->{OutlinedTextField(stop.query,{stops[index]=stop.copy(query=it)},label={Text("Search place or landmark")},singleLine=true,modifier=Modifier.fillMaxWidth())
       OutlinedButton(enabled=stop.query.trim().length>=3,onClick={scope.launch{error="";searchIndex=index
        try{places=withContext(Dispatchers.IO){api.getArray("/stops/map-search?q="+java.net.URLEncoder.encode(stop.query.trim(),"UTF-8"))}}
        catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Search unavailable"}
        catch(e:Exception){error=e.message?:"Search unavailable"}
       }}){Text("Search places")}
       if(searchIndex==index)(0 until places.length()).mapNotNull{places.optJSONObject(it)}.forEach{place->TextButton(onClick={
        stops[index]=stops[index].copy(name=place.optString("name"),latitude=place.optString("latitude"),longitude=place.optString("longitude"));places=JSONArray();searchIndex=-1
       }){Text(place.optString("name")+" · "+place.optString("address"))}}
      }
      "Maps link"->{OutlinedTextField(stop.link,{stops[index]=stop.copy(link=it)},label={Text("Google Maps share link")},singleLine=true,modifier=Modifier.fillMaxWidth())
       OutlinedButton(enabled=stop.link.startsWith("https://"),onClick={scope.launch{error=""
        try{val found=withContext(Dispatchers.IO){api.getObject("/stops/resolve-link?link="+java.net.URLEncoder.encode(stop.link,"UTF-8"))}
         if(index in stops.indices)stops[index]=stops[index].copy(latitude=found.optString("latitude"),longitude=found.optString("longitude"))}
        catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Map link unavailable"}
        catch(e:Exception){error=e.message?:"Map link unavailable"}
       }}){Text("Use Maps link")}
      }
      "My location"->OutlinedButton(onClick={locationIndex=index
       if(context.checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED||context.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED)useLocation(index)
       else locationPermission.launch(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION,Manifest.permission.ACCESS_COARSE_LOCATION))}){Text("Use my location")}
      "Pin on map"->OutlinedButton(onClick={pinIndex=index}){Text("Choose on map")}
      "Manual"->{OutlinedTextField(stop.latitude,{stops[index]=stop.copy(latitude=it)},label={Text("Latitude")},singleLine=true,modifier=Modifier.fillMaxWidth())
       OutlinedTextField(stop.longitude,{stops[index]=stop.copy(longitude=it)},label={Text("Longitude")},singleLine=true,modifier=Modifier.fillMaxWidth())}
     }
     if(stop.latitude.isNotBlank()&&stop.longitude.isNotBlank())Text("Selected: ${stop.latitude}, ${stop.longitude}",color=green,style=MaterialTheme.typography.bodySmall)
     if(stop.mode=="My location"&&locationInfo.isNotBlank())Text(locationInfo,color=muted,style=MaterialTheme.typography.bodySmall)
     if(stops.size>2)TextButton(onClick={stops.removeAt(index)}){Text("Remove stop")}
    }
    OutlinedButton(onClick={stops.add(DraftStop())},enabled=stops.size<100){Text("Add another stop")}
   }
  }
  if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  Button(enabled=!busy,onClick={scope.launch{
   error="";busy=true
   try{
    val stopList=JSONArray();stops.forEach{stop->
     stopList.put(JSONObject().put("name",stop.name.trim()).put("latitude",stop.latitude.toDouble())
      .put("longitude",stop.longitude.toDouble()))}
    val body=JSONObject()
     .put("bus",JSONObject().put("name",fields["bus_name"]?.trim()).put("registration",fields["registration"]?.trim())
      .put("capacity",fields["capacity"]?.toInt()).put("status","active"))
     .put("driver",JSONObject().put("name",fields["driver_name"]?.trim()).put("phone",fields["phone"]?.trim())
      .put("licence_number",fields["licence_number"]?.trim()).put("licence_expires_on",fields["licence_expires_on"]?.trim()).put("active",true))
     .put("device",JSONObject().put("name",fields["device_name"]?.trim()).put("platform",fields["platform"]).put("active",true))
     .put("route",JSONObject().put("name",fields["route_name"]?.trim()).put("code",fields["route_code"]?.trim()).put("status","active"))
     .put("stops",stopList)
    result=withContext(Dispatchers.IO){api.mutate("/quick-setup","POST",body)};onSaved()
   }catch(e:ApiError){if(e.status==401)onExpired() else error=e.message?:"Setup failed"}
    catch(e:Exception){error=e.message?:"Check all fields and stop coordinates"}
   finally{busy=false}
  }},modifier=Modifier.fillMaxWidth().height(52.dp)){Text(if(busy)"Creating…" else "Create and assign all")}
 }
 if(pinIndex in stops.indices){val index=pinIndex;val stop=stops[index]
  StopPinDialog(stop.latitude.toDoubleOrNull(),stop.longitude.toDoubleOrNull(),onClose={pinIndex=-1},onPick={lat,lon->
   if(index in stops.indices)stops[index]=stops[index].copy(latitude="%.7f".format(java.util.Locale.US,lat),longitude="%.7f".format(java.util.Locale.US,lon))
  })
 }
}
