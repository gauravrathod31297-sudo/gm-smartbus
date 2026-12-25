package com.gmsmartbus.console

import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowDownward
import androidx.compose.material.icons.filled.ArrowUpward
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject

private fun list(data:JSONArray)=(0 until data.length()).mapNotNull{data.optJSONObject(it)}

@Composable internal fun BusRouteDialog(bus:JSONObject,api:NativeApi,onClose:()->Unit,onSaved:()->Unit){
 val scope=rememberCoroutineScope();var routes by remember{mutableStateOf(emptyList<JSONObject>())}
 var choice by remember{mutableStateOf(bus.optString("route_id").takeUnless{it=="null"}.orEmpty())}
 var error by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)}
 LaunchedEffect(Unit){try{routes=withContext(Dispatchers.IO){list(api.getArray("/routes?limit=100"))}}
  catch(e:Exception){error=e.message?:"Could not load routes"}}
 AlertDialog(onDismissRequest=onClose,title={Text("Route · "+bus.optString("registration"))},
  text={Column(Modifier.heightIn(max=450.dp).verticalScroll(rememberScrollState())){
   Text("A route can belong to one bus. The device syncs that bus's route.")
   Row(verticalAlignment=Alignment.CenterVertically){RadioButton(choice=="",{choice=""});Text("No route")}
   routes.filter{it.optString("status")=="active"&&(it.isNull("assigned_bus_registration")||it.optString("assigned_bus_registration")==bus.optString("registration"))}.forEach{item->
    Row(verticalAlignment=Alignment.CenterVertically){RadioButton(choice==item.optString("id"),{choice=item.optString("id")});Text(item.optString("name")+" · "+item.optString("code"))}}
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  }},
  confirmButton={TextButton(enabled=!busy,onClick={scope.launch{busy=true;error=""
   try{withContext(Dispatchers.IO){api.mutate("/fleet/buses/"+bus.optString("id")+"/route","PUT",
    JSONObject().put("route_id",choice.ifBlank{JSONObject.NULL}))};onSaved()}
   catch(e:Exception){error=e.message?:"Could not assign route"}finally{busy=false}
  }}){Text("Save route")}},
  dismissButton={TextButton(onClick=onClose){Text("Cancel")}})
}

@Composable internal fun RouteStopsDialog(route:JSONObject,api:NativeApi,onClose:()->Unit,onSaved:()->Unit){
 val scope=rememberCoroutineScope()
 var selected by remember(route){mutableStateOf(emptyList<JSONObject>())}
 var available by remember(route){mutableStateOf(emptyList<JSONObject>())}
 var loading by remember{mutableStateOf(true)}
 var busy by remember{mutableStateOf(false)}
 var error by remember{mutableStateOf("")}
 LaunchedEffect(route.optString("id")){
  try{
   val result=withContext(Dispatchers.IO){api.getObject("/routes/"+route.optString("id"))}
   selected=list(result.optJSONArray("up")?:JSONArray())
   available=withContext(Dispatchers.IO){list(api.getArray("/stops?limit=100"))}
  }catch(e:Exception){error=e.message?:"Could not load route stops"}finally{loading=false}
 }
 AlertDialog(onDismissRequest=onClose,title={Text("Stops · "+route.optString("name"))},
  text={Column(Modifier.heightIn(max=510.dp).verticalScroll(rememberScrollState())){
   Text("Outward order follows this list. Return order reverses automatically when no custom return is set.",style=MaterialTheme.typography.bodySmall)
   if(loading)CircularProgressIndicator(Modifier.padding(18.dp))
   selected.forEachIndexed{index,stop->
    Row(Modifier.fillMaxWidth().padding(vertical=4.dp),verticalAlignment=Alignment.CenterVertically){
     Text((index+1).toString()+". "+stop.optString("name"),Modifier.weight(1f))
     IconButton(onClick={if(index>0){val copy=selected.toMutableList();val old=copy[index];copy[index]=copy[index-1];copy[index-1]=old;selected=copy}},enabled=index>0){Icon(Icons.Default.ArrowUpward,"Move up")}
     IconButton(onClick={if(index<selected.lastIndex){val copy=selected.toMutableList();val old=copy[index];copy[index]=copy[index+1];copy[index+1]=old;selected=copy}},enabled=index<selected.lastIndex){Icon(Icons.Default.ArrowDownward,"Move down")}
     IconButton(onClick={selected=selected.filterIndexed{i,_->i!=index}}){Icon(Icons.Default.Delete,"Remove")}
    }
   }
   Spacer(Modifier.height(12.dp));Text("Add an existing stop",style=MaterialTheme.typography.titleSmall)
   available.filter{item->item.optBoolean("active")&&selected.none{it.optString("id")==item.optString("id")}}.take(100).forEach{item->
    TextButton(onClick={selected=selected+item},modifier=Modifier.fillMaxWidth()){Text("+ "+item.optString("name"))}
   }
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  }},
  confirmButton={TextButton(enabled=!loading&&!busy,onClick={scope.launch{
   busy=true;error=""
   try{withContext(Dispatchers.IO){api.mutate("/routes/"+route.optString("id")+"/directions/up/stops","PUT",
    JSONObject().put("stop_ids",JSONArray(selected.map{it.optString("id")})))};onSaved();onClose()}
   catch(e:Exception){error=e.message?:"Could not save order"}finally{busy=false}
  }}){Text("Save order")}},
  dismissButton={TextButton(onClick=onClose){Text("Cancel")}})
}
