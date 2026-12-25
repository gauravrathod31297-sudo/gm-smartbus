package com.gmsmartbus.console

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import org.json.JSONObject

internal object ReleaseUpdates {
 private const val channel="smartbus-dashboard-updates"
 private const val jobId=23017
 fun valid(offer:JSONObject?):Boolean = offer!=null &&
  offer.optInt("build_code")>BuildConfig.VERSION_CODE &&
  offer.optString("url").startsWith("https://smartbus.example.com/downloads/")

 fun schedule(context:Context){
  val service=ComponentName(context,ReleaseUpdateJob::class.java)
  val job=JobInfo.Builder(jobId,service)
   .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
   .setPeriodic(6*60*60*1000L,60*60*1000L)
   .setPersisted(true).build()
  (context.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler).schedule(job)
 }

 fun notificationsAllowed(context:Context):Boolean = Build.VERSION.SDK_INT<33 ||
  context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED

 fun notifyOnce(context:Context,offer:JSONObject){
  if(!valid(offer)||!notificationsAllowed(context))return
  val build=offer.optInt("build_code")
  val prefs=context.getSharedPreferences("smartbus-update-notices",Context.MODE_PRIVATE)
  if(prefs.getInt("notified-build",0)>=build)return
  val manager=context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
  manager.createNotificationChannel(NotificationChannel(channel,"Dashboard updates",NotificationManager.IMPORTANCE_DEFAULT))
  val intent=PendingIntent.getActivity(context,jobId,Intent(context,MainActivity::class.java),PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
  val title=if(offer.optString("action")=="rollback")"Stable dashboard release available" else "Dashboard update available"
  val notification=Notification.Builder(context,channel).setSmallIcon(R.drawable.ic_smartbus_console)
   .setContentTitle(title).setContentText("${BuildConfig.APP_TITLE} ${offer.optString("version")} is ready. Open the app to update.")
   .setContentIntent(intent).setAutoCancel(true).build()
  manager.notify(jobId,notification)
  prefs.edit().putInt("notified-build",build).apply()
 }
}

class ReleaseUpdateJob:JobService(){
 override fun onStartJob(params:JobParameters):Boolean{
  Thread({try{NativeApi(applicationContext).availableRelease()?.let{ReleaseUpdates.notifyOnce(applicationContext,it)}}
   catch(_:Exception){}finally{jobFinished(params,false)}},"smartbus-release-check").start()
  return true
 }
 override fun onStopJob(params:JobParameters)=true
}
