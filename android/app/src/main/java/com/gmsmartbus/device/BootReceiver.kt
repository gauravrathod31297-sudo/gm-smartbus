package com.gmsmartbus.device

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch

class BootReceiver:BroadcastReceiver(){
 override fun onReceive(context:Context,intent:Intent){
  if(intent.action!=Intent.ACTION_BOOT_COMPLETED&&intent.action!=Intent.ACTION_MY_PACKAGE_REPLACED)return
  val pending=goAsync()
  CoroutineScope(Dispatchers.IO).launch{
   try{
    if(CredentialStore(context).load()==null)return@launch
    val foregroundLocation=ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_FINE_LOCATION)==PackageManager.PERMISSION_GRANTED||
      ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED
    val backgroundLocation=Build.VERSION.SDK_INT<29||ContextCompat.checkSelfPermission(context,Manifest.permission.ACCESS_BACKGROUND_LOCATION)==PackageManager.PERMISSION_GRANTED
    if(!foregroundLocation||!backgroundLocation)return@launch
    val app=context.applicationContext as SmartBusApp
    if(app.db.store().activeOnce()!=null){
     runCatching{ContextCompat.startForegroundService(context,Intent(context,TrackingService::class.java))}
    }
   }finally{pending.finish()}
  }
 }
}
