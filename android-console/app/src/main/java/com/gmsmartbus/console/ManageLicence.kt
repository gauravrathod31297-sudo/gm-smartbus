package com.gmsmartbus.console

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject
import org.json.JSONArray

@Composable internal fun ClientLicenceDialog(client:JSONObject,api:NativeApi,onClose:()->Unit,onSaved:()->Unit){
 val scope=rememberCoroutineScope()
 var plan by remember{mutableStateOf(client.optString("plan","Trial"))}
 var seats by remember{mutableStateOf(client.optString("max_users","25"))}
 var expiry by remember{mutableStateOf(client.optString("licence_expires_at").take(16))}
 var busy by remember{mutableStateOf(false)};var error by remember{mutableStateOf("")}
 AlertDialog(onDismissRequest=onClose,title={Text("Licence · "+client.optString("name"))},
  text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=420.dp),verticalArrangement=Arrangement.spacedBy(12.dp)){
   Text("Changes affect login and permitted active-user seats. Check the signed customer order first.")
   OutlinedTextField(plan,{plan=it},label={Text("Plan")},singleLine=true,modifier=Modifier.fillMaxWidth())
   OutlinedTextField(seats,{seats=it},label={Text("Maximum active users")},singleLine=true,modifier=Modifier.fillMaxWidth())
   OutlinedTextField(expiry,{expiry=it},label={Text("Expiry UTC (YYYY-MM-DDTHH:MM)")},singleLine=true,modifier=Modifier.fillMaxWidth())
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  }},
  confirmButton={TextButton(enabled=!busy&&plan.length>=2&&seats.toIntOrNull()!=null&&expiry.length==16,onClick={scope.launch{
   busy=true;error=""
   try{withContext(Dispatchers.IO){api.mutate("/clients/"+client.optString("id")+"/licence","PUT",
    JSONObject().put("plan",plan.trim()).put("max_users",seats.toInt()).put("expires_at",expiry+":00Z"))};onSaved()}
   catch(e:Exception){error=e.message?:"Licence change failed"}finally{busy=false}
  }}){Text("Save licence")}},dismissButton={TextButton(onClick=onClose){Text("Cancel")}})
}

@Composable internal fun ClientAdminResetDialog(client:JSONObject,api:NativeApi,onClose:()->Unit){
 val scope=rememberCoroutineScope();var admins by remember{mutableStateOf(JSONArray())}
 var selected by remember{mutableStateOf("")};var busy by remember{mutableStateOf(false)}
 var error by remember{mutableStateOf("")};var sent by remember{mutableStateOf(false)}
 LaunchedEffect(client.optString("id")){try{admins=withContext(Dispatchers.IO){api.getArray("/clients/"+client.optString("id")+"/admins")}}
  catch(e:Exception){error=e.message?:"Could not load administrators"}}
 AlertDialog(onDismissRequest=onClose,title={Text("Reset client administrator")},
  text={Column(Modifier.verticalScroll(rememberScrollState()).heightIn(max=420.dp)){
   Text("Company: "+client.optString("name"))
   Text("Choose the administrator who should receive an email OTP.")
   (0 until admins.length()).mapNotNull{admins.optJSONObject(it)}.forEach{admin->
    Row{RadioButton(selected==admin.optString("id"),{selected=admin.optString("id")});Text(admin.optString("name")+" · "+admin.optString("email"),Modifier.padding(top=12.dp))}}
   if(sent)Text("Reset email queued.",color=green)
   if(error.isNotBlank())Text(error,color=MaterialTheme.colorScheme.error)
  }},
  confirmButton={TextButton(enabled=!busy&&selected.isNotBlank()&&!sent,onClick={scope.launch{
   busy=true;error=""
   try{withContext(Dispatchers.IO){api.mutate("/clients/"+client.optString("id")+"/admins/"+selected+"/reset","POST")};sent=true}
   catch(e:Exception){error=e.message?:"Could not send reset email"}finally{busy=false}
  }}){Text("Send reset OTP")}},dismissButton={TextButton(onClick=onClose){Text("Close")}})
}
