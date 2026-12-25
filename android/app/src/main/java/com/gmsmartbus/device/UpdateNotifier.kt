package com.gmsmartbus.device

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import androidx.core.app.NotificationCompat

internal object UpdateNotifier{
 fun check(context:Context){
  val release=DeviceApi(CredentialStore(context)).get("device/release/android")
  val version=release.optString("version")
  val link=release.optString("url")
  val rollback=release.optString("action","update")=="rollback"
  val installable=if(rollback)release.optInt("build_code",0)>BuildConfig.VERSION_CODE else isNewerRelease(BuildConfig.VERSION_NAME,version)
  if(!installable||!link.startsWith("https://"))return
  val settings=context.getSharedPreferences("app-update",Context.MODE_PRIVATE)
  val key="${if(rollback)"rollback" else "update"}:$version:${release.optInt("build_code",0)}"
  if(settings.getString("notified-version","")==key)return
  val manager=context.getSystemService(NotificationManager::class.java)
  manager.createNotificationChannel(NotificationChannel("updates","App updates",NotificationManager.IMPORTANCE_DEFAULT))
  val open=PendingIntent.getActivity(context,62,Intent(context,MainActivity::class.java),PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
  manager.notify(62,NotificationCompat.Builder(context,"updates")
   .setSmallIcon(android.R.drawable.stat_sys_download_done)
   .setContentTitle(if(rollback)"GM SmartBus rollback available" else "GM SmartBus update available")
   .setContentText(if(rollback)"Stable version $version is ready. Tap to install the rollback." else "Version $version is ready. Tap to update this device.")
   .setContentIntent(open).setAutoCancel(true).build())
  settings.edit().putString("notified-version",key).apply()
 }
}
