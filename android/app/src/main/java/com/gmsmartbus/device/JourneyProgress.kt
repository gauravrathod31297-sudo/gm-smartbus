package com.gmsmartbus.device

import kotlin.math.asin
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.max
import kotlin.math.min
import kotlin.math.abs

internal data class MatchStop(val id:String,val sequence:Int,val latitude:Double,val longitude:Double)
internal data class MatchRoute(val id:String,val versionId:String,val up:List<MatchStop>,val down:List<MatchStop>)
internal data class JourneyMatch(val routeId:String,val versionId:String,val direction:String,val completedSequence:Int,val nextStopId:String,val score:Double)

/** Ambiguous overlapping routes return null so the device never announces a guessed stop. */
internal fun matchJourney(previous:GpsEvent?,current:GpsEvent,routes:List<MatchRoute>):JourneyMatch?{
 if(previous==null||previous.accuracy>60f||current.accuracy>40f)return null
 val elapsed=(current.recordedAt-previous.recordedAt)/1000.0
 if(elapsed !in 2.0..45.0)return null
 val metresPerLon=111320.0*cos(Math.toRadians(current.latitude))
 val dx=(current.longitude-previous.longitude)*metresPerLon
 val dy=(current.latitude-previous.latitude)*111320.0
 val movement=kotlin.math.hypot(dx,dy)
 if(movement<max(12.0,current.accuracy.toDouble()*.8))return null
 val matches=mutableListOf<JourneyMatch>()
 for(route in routes)for((direction,stops) in listOf("up" to route.up,"down" to route.down)){
  if(stops.size>=2){
   val first=stops[0];val second=stops[1]
   val ax=(second.longitude-first.longitude)*metresPerLon
   val ay=(second.latitude-first.latitude)*111320.0
   val length=kotlin.math.hypot(ax,ay)
   val heading=if(length>=50.0)(dx*ax+dy*ay)/(movement*length) else 0.0
   val distance=distanceMeters(current.latitude,current.longitude,first.latitude,first.longitude)
   val closing=distanceMeters(previous.latitude,previous.longitude,first.latitude,first.longitude)-distance
   if(distance<=200.0&&closing>=max(5.0,current.accuracy.toDouble()*.2)&&heading>=.55)
    matches+=JourneyMatch(route.id,route.versionId,direction,0,first.id,distance+(1-heading)*100+30)
  }
  for(index in 0 until stops.size-1){
   val start=stops[index];val end=stops[index+1]
   val ax=(end.longitude-start.longitude)*metresPerLon
   val ay=(end.latitude-start.latitude)*111320.0
   val length=kotlin.math.hypot(ax,ay)
   if(length<50.0)continue
   val heading=(dx*ax+dy*ay)/(movement*length)
   val endDistance=distanceMeters(current.latitude,current.longitude,end.latitude,end.longitude)
   val closing=distanceMeters(previous.latitude,previous.longitude,end.latitude,end.longitude)-endDistance
   val nearStop=endDistance<=250.0&&closing>=max(5.0,current.accuracy.toDouble()*.2)&&heading>=.45
   if(heading<.72&&!nearStop)continue
   val px=(current.longitude-start.longitude)*metresPerLon
   val py=(current.latitude-start.latitude)*111320.0
   val progress=(px*ax+py*ay)/(length*length)
   if((progress<-.08||progress>1.08)&&!nearStop)continue
   val cross=abs(px*ay-py*ax)/length
   if(cross>min(180.0,max(60.0,length*.12))&&!nearStop)continue
   val score=cross+(1-heading)*100+max(0.0,max(-progress,progress-1))*length
   matches+=JourneyMatch(route.id,route.versionId,direction,start.sequence,end.id,score)
   if(start.sequence>1&&distanceMeters(current.latitude,current.longitude,start.latitude,start.longitude)<=70.0&&heading>=.6&&progress<=.08)
    matches+=JourneyMatch(route.id,route.versionId,direction,start.sequence-1,start.id,score-1.0)
  }
 }
 matches.sortBy{it.score}
 val best=matches.firstOrNull()?:return null
 val rival=matches.firstOrNull{it.routeId!=best.routeId||it.direction!=best.direction}
 if(rival!=null&&rival.score<best.score+max(35.0,current.accuracy.toDouble()*1.5))return null
 return best
}

internal fun distanceMeters(a:Double,b:Double,c:Double,d:Double):Double{
 val radius=6371000.0
 val lat=Math.toRadians(c-a)
 val lon=Math.toRadians(d-b)
 val haversine=sin(lat/2).pow(2)+cos(Math.toRadians(a))*cos(Math.toRadians(c))*sin(lon/2).pow(2)
 return 2*radius*asin(sqrt(haversine))
}

/** Local Room stop keys include route version and direction; the API needs the UUID. */
internal fun serverStopId(cachedId:String):String=cachedId.substringAfterLast(':')

/** A stop is a 15 m circle, independent of heading or vehicle speed. */
internal fun insideStopGeofence(fix:GpsEvent,latitude:Double,longitude:Double):Boolean =
 fix.accuracy in 0f..15f && distanceMeters(fix.latitude,fix.longitude,latitude,longitude)<=15.0

/** Re-arm only the current stop if a previous app version reached it without speaking. */
internal fun missedReachedStop(fix:GpsEvent,stops:List<CachedStop>,currentSequence:Int,announcedSequence:Int):CachedStop? =
 stops.firstOrNull{it.sequence==currentSequence&&it.sequence>announcedSequence&&
  insideStopGeofence(fix,it.latitude,it.longitude)}

/** A departed stop can announce on a later return, but GPS jitter cannot rearm it. */
internal fun canRepeatStop(fix:GpsEvent,stop:CachedStop,lastAnnouncementAt:Long,departed:Boolean):Boolean =
 departed&&fix.recordedAt-lastAnnouncementAt>=60_000L&&
 insideStopGeofence(fix,stop.latitude,stop.longitude)

/** A later outward leg can start at stop 1 even if the previous leg ended mid-route. */
internal fun restartAtRouteStart(fix:GpsEvent,first:CachedStop,currentSequence:Int,matchedSequence:Int):Boolean =
 currentSequence>matchedSequence&&matchedSequence<=1&&fix.accuracy<=35f&&
 distanceMeters(fix.latitude,fix.longitude,first.latitude,first.longitude)<=100.0

/** Resolve a parked bus at a unique route endpoint after two precise GPS fixes. */
internal fun matchEndpointGeofence(previous:GpsEvent?,current:GpsEvent,routes:List<MatchRoute>):JourneyMatch?{
 if(previous==null||previous.tripId!=current.tripId)return null
 val elapsed=(current.recordedAt-previous.recordedAt)/1000.0
 if(elapsed !in 1.0..45.0||previous.accuracy !in 0f..20f)return null
 val matches=mutableListOf<JourneyMatch>()
 for(route in routes)for((direction,stops) in listOf("up" to route.up,"down" to route.down)){
  if(stops.size<2)continue
  val first=stops.first()
  if(insideStopGeofence(current,first.latitude,first.longitude)&&
     insideStopGeofence(previous,first.latitude,first.longitude))
   matches+=JourneyMatch(route.id,route.versionId,direction,0,first.id,
    distanceMeters(current.latitude,current.longitude,first.latitude,first.longitude))
 }
 return matches.singleOrNull()
}

/** Advances only to the next stop in the selected direction; a nearby later stop cannot skip the route. */
internal fun reachedNextStop(currentSequence:Int,stops:List<CachedStop>,latitude:Double,longitude:Double,accuracy:Float):Int?{
 if(accuracy>15f||accuracy<0f)return null
 val next=stops.firstOrNull{it.sequence>currentSequence}?:return null
 return next.sequence.takeIf{distanceMeters(latitude,longitude,next.latitude,next.longitude)<=15.0}
}

/** Restore monotonic progress when a stop was passed without a usable GPS fix. */
internal fun recoveredStopSequence(previous:GpsEvent?,current:GpsEvent,stops:List<CachedStop>,currentSequence:Int):Int{
 if(previous==null||previous.tripId!=current.tripId||current.accuracy>35f||previous.accuracy>60f)return currentSequence
 val elapsed=(current.recordedAt-previous.recordedAt)/1000.0
 if(elapsed !in 2.0..45.0)return currentSequence
 val metresPerLon=111320.0*cos(Math.toRadians(current.latitude))
 val movementX=(current.longitude-previous.longitude)*metresPerLon
 val movementY=(current.latitude-previous.latitude)*111320.0
 val movement=sqrt(movementX*movementX+movementY*movementY)
 if(movement<8.0)return currentSequence
 var recovered=currentSequence
 for(index in 0 until (stops.size-1)){
  val from=stops[index];val to=stops[index+1]
  if(from.sequence<=currentSequence)continue
  val ax=(to.longitude-from.longitude)*metresPerLon
  val ay=(to.latitude-from.latitude)*111320.0
  val length2=ax*ax+ay*ay
  if(length2<2500.0)continue
  val px=(current.longitude-from.longitude)*metresPerLon
  val py=(current.latitude-from.latitude)*111320.0
  val progress=(px*ax+py*ay)/length2
  val cross=abs(px*ay-py*ax)/sqrt(length2)
  val heading=(movementX*ax+movementY*ay)/(movement*sqrt(length2))
  val onCorridor=progress>=0.15&&progress<=1.15&&cross<=max(45.0,current.accuracy*2.0)&&heading>=0.5
  val fromDistance=distanceMeters(current.latitude,current.longitude,from.latitude,from.longitude)
  val toDistance=distanceMeters(current.latitude,current.longitude,to.latitude,to.longitude)
  val oldFrom=distanceMeters(previous.latitude,previous.longitude,from.latitude,from.longitude)
  val oldTo=distanceMeters(previous.latitude,previous.longitude,to.latitude,to.longitude)
  val aroundBend=cross<=min(300.0,max(120.0,sqrt(length2)*0.25))&&toDistance<=min(1500.0,sqrt(length2)*0.6)&&fromDistance>toDistance+max(30.0,current.accuracy*2.0)&&fromDistance-oldFrom>=3.0&&oldTo-toDistance>=3.0
  if(onCorridor||aroundBend)recovered=max(recovered,from.sequence)
 }
 if(stops.size>=2&&recovered==stops.last().sequence-1){
  val from=stops[stops.lastIndex-1];val to=stops.last()
  val ax=(to.longitude-from.longitude)*metresPerLon
  val ay=(to.latitude-from.latitude)*111320.0
  val length2=ax*ax+ay*ay
  if(length2>=2500.0){
   val px=(current.longitude-from.longitude)*metresPerLon
   val py=(current.latitude-from.latitude)*111320.0
   val oldPx=(previous.longitude-from.longitude)*metresPerLon
   val oldPy=(previous.latitude-from.latitude)*111320.0
   val progress=(px*ax+py*ay)/length2
   val oldProgress=(oldPx*ax+oldPy*ay)/length2
   val cross=abs(px*ay-py*ax)/sqrt(length2)
   val heading=(movementX*ax+movementY*ay)/(movement*sqrt(length2))
   if(oldProgress<1.0&&progress>=1.0&&progress<=1.15&&
      cross<=max(35.0,current.accuracy*1.5)&&heading>=0.7&&
      distanceMeters(current.latitude,current.longitude,to.latitude,to.longitude)<=150.0)
    recovered=to.sequence
  }
 }
 return recovered
}

/** Estimate the next-stop approach from successive fresh fixes, including the first stop. */
internal fun shouldAnnounce(previous:GpsEvent?,current:GpsEvent,from:CachedStop?,next:CachedStop,leadSeconds:Double=17.0):Boolean{
 if(previous==null||previous.tripId!=current.tripId)return false
 if(current.accuracy>40f||previous.accuracy>60f||current.accuracy<0f)return false
 val elapsed=(current.recordedAt-previous.recordedAt)/1000.0
 if(elapsed !in 2.0..45.0)return false
 if(current.speed>40f||previous.speed>40f)return false
 val distance=distanceMeters(current.latitude,current.longitude,next.latitude,next.longitude)
 val oldDistance=distanceMeters(previous.latitude,previous.longitude,next.latitude,next.longitude)
 val closing=oldDistance-distance
 if(closing<max(3.0,current.accuracy.toDouble()*0.15))return false
 val closingSpeed=closing/elapsed
 val reportedSpeed=if(current.speed>=1.2f)current.speed.toDouble() else closingSpeed
 if(closingSpeed<1.2||reportedSpeed>40.0)return false
 val approachSpeed=closingSpeed*0.7+reportedSpeed*0.3
 val triggerDistance=min(650.0,max(55.0,approachSpeed*(leadSeconds+4.0)))
 if(distance>triggerDistance||distance<max(12.0,current.accuracy.toDouble()*0.5)||distance/approachSpeed>leadSeconds)return false
 if(from==null)return true
 val metresPerLon=111320.0*cos(Math.toRadians(current.latitude))
 val ax=(next.longitude-from.longitude)*metresPerLon
 val ay=(next.latitude-from.latitude)*111320.0
 val routeLength=ax*ax+ay*ay
 if(routeLength<25.0)return true
 val dx=(current.longitude-previous.longitude)*metresPerLon
 val dy=(current.latitude-previous.latitude)*111320.0
 val travel=sqrt(dx*dx+dy*dy)
 return travel>=3.0&&(dx*ax+dy*ay)/(travel*sqrt(routeLength))>=-0.15
}
