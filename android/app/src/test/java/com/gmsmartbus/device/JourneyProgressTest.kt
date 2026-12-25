package com.gmsmartbus.device

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class JourneyProgressTest{
 private val stops=listOf(
  CachedStop("one","v","up",1,"First",null,null,null,23.0,72.0),
  CachedStop("two","v","up",2,"Second",null,null,null,23.001,72.001),
  CachedStop("three","v","up",3,"Third",null,null,null,23.002,72.002)
 )
 @Test fun gpsChoosesRouteAndReturnDirectionWithoutGuessingOverlaps(){
  val up=(0..3).map{index->MatchStop("s$index",index+1,0.0,index*.01)}
  val down=up.asReversed().mapIndexed{index,point->point.copy(sequence=index+1)}
  val route=MatchRoute("route","v",up,down)
  val other=MatchRoute("other","v2",up.map{it.copy(latitude=.02)},emptyList())
  val forward=matchJourney(event("a",0.0,.013,time=10000),event("b",0.0,.014,time=20000),listOf(route,other))
  assertEquals("route",forward?.routeId);assertEquals("up",forward?.direction);assertEquals("s2",forward?.nextStopId)
  val reverse=matchJourney(event("a",0.0,.017,time=10000),event("b",0.0,.016,time=20000),listOf(route,other))
  assertEquals("down",reverse?.direction);assertEquals("s1",reverse?.nextStopId)
  assertNull(matchJourney(event("a",0.0,.013,time=10000),event("b",0.0,.014,accuracy=80f,time=20000),listOf(route)))
  assertNull(matchJourney(event("a",0.0,.013,time=10000),event("b",0.0,.014,time=20000),listOf(route,route.copy(id="overlap"))))
  val first=matchJourney(event("a",0.0,-.0018,time=10000),event("b",0.0,-.0014,time=20000),listOf(route,other))
  assertEquals("s0",first?.nextStopId)
  val bend=matchJourney(event("a",.002,.0088,time=10000),event("b",.002,.0095,time=20000),listOf(route,other))
  assertEquals("s1",bend?.nextStopId)
 }
 @Test fun startsAtMiddleStopInBothDirections(){
  val up=(0..2).map{index->MatchStop("s$index",index+1,0.0,index*.01)}
  val down=up.asReversed().mapIndexed{index,point->point.copy(sequence=index+1)}
  val route=MatchRoute("route","v",up,down)
  val outward=matchJourney(event("a",0.0,.0096,time=10000),event("b",0.0,.0101,time=20000),listOf(route))
  assertEquals("up",outward?.direction);assertEquals("s1",outward?.nextStopId);assertEquals(1,outward?.completedSequence)
  val inward=matchJourney(event("a",0.0,.0104,time=10000),event("b",0.0,.0099,time=20000),listOf(route))
  assertEquals("down",inward?.direction);assertEquals("s1",inward?.nextStopId);assertEquals(1,inward?.completedSequence)
 }
 @Test fun advancesOnlyToNextStop(){
  assertEquals(1,reachedNextStop(0,stops,23.0,72.0,8f))
  assertNull(reachedNextStop(0,stops,23.002,72.002,8f))
  assertEquals(2,reachedNextStop(1,stops,23.001,72.001,8f))
 }
 @Test fun rejectsInaccurateFix(){assertNull(reachedNextStop(0,stops,23.0,72.0,80f))}
 @Test fun fifteenMetreGeofenceWorksFromEveryDirectionAndRejectsPoorFixes(){
  val stop=stops.first()
  val offset=10.0/111320.0
  for((lat,lon) in listOf(stop.latitude+offset to stop.longitude,stop.latitude-offset to stop.longitude,
   stop.latitude to stop.longitude+offset,stop.latitude to stop.longitude-offset)){
   assertEquals(true,insideStopGeofence(event("near",lat,lon,speed=0f),stop.latitude,stop.longitude))
   assertEquals(1,reachedNextStop(0,stops,lat,lon,8f))
  }
  assertEquals(false,insideStopGeofence(event("far",stop.latitude+20.0/111320.0,stop.longitude),stop.latitude,stop.longitude))
  assertEquals(false,insideStopGeofence(event("blurred",stop.latitude,stop.longitude,accuracy=30f),stop.latitude,stop.longitude))
  assertNull(reachedNextStop(0,stops,stop.latitude+20.0/111320.0,stop.longitude,8f))
 }
 @Test fun parkedBusMatchesOnlyUniquePreciseEndpoint(){
  val up=(0..2).map{MatchStop("s$it",it+1,23.0,72.0+it*.001)}
  val down=up.asReversed().mapIndexed{index,stop->stop.copy(sequence=index+1)}
  val route=MatchRoute("route","v",up,down)
  val before=event("before",23.0,72.0,speed=0f,time=10000)
  val after=event("after",23.0,72.0,speed=0f,time=15000)
  val match=matchEndpointGeofence(before,after,listOf(route))
  assertEquals("up",match?.direction)
  assertEquals("s0",match?.nextStopId)
  assertNull(matchEndpointGeofence(before,after.copy(accuracy=40f),listOf(route)))
  assertNull(matchEndpointGeofence(before,after,listOf(route,route.copy(id="overlap"))))
  assertNull(matchEndpointGeofence(before,after.copy(latitude=23.001),listOf(route)))
 }
 @Test fun previouslyReachedButUnannouncedStopIsRearmedOnlyInsideItsCircle(){
  val near=event("near",23.0+10.0/111320.0,72.0,speed=0f)
  assertEquals("one",missedReachedStop(near,stops,1,0)?.id)
  assertNull(missedReachedStop(near,stops,1,1))
  assertNull(missedReachedStop(near,stops,2,0))
  assertNull(missedReachedStop(near.copy(accuracy=40f),stops,1,0))
 }
 @Test fun announcementUploadUsesActualStopUuid(){
  assertEquals("bd19f64d-cfe2-4c7c-96c6-292f54b2365a",serverStopId("version:up:bd19f64d-cfe2-4c7c-96c6-292f54b2365a"))
  assertEquals("bd19f64d-cfe2-4c7c-96c6-292f54b2365a",serverStopId("bd19f64d-cfe2-4c7c-96c6-292f54b2365a"))
 }
 @Test fun repeatVisitNeedsDepartureCooldownAndAccurateReentry(){
  val stop=stops.first()
  val firstAt=10000L
  val near=event("return",stop.latitude,stop.longitude,accuracy=6f,time=firstAt+70000)
  assertEquals(true,canRepeatStop(near,stop,firstAt,true))
  assertEquals(false,canRepeatStop(near,stop,firstAt,false))
  assertEquals(false,canRepeatStop(near.copy(recordedAt=firstAt+30000),stop,firstAt,true))
  assertEquals(false,canRepeatStop(near.copy(latitude=stop.latitude+20.0/111320.0),stop,firstAt,true))
  assertEquals(false,canRepeatStop(near.copy(accuracy=30f),stop,firstAt,true))
 }
 @Test fun previousMidRouteProgressResetsOnlyWhenRouteStartIsRecognized(){
  val atFirst=event("return",23.0,72.0,accuracy=6f,time=90000)
  assertEquals(true,restartAtRouteStart(atFirst,stops.first(),2,0))
  assertEquals(true,restartAtRouteStart(atFirst,stops.first(),2,1))
  assertEquals(false,restartAtRouteStart(atFirst,stops.first(),1,1))
  assertEquals(false,restartAtRouteStart(atFirst.copy(latitude=23.002),stops.first(),2,0))
  assertEquals(false,restartAtRouteStart(atFirst.copy(accuracy=80f),stops.first(),2,0))
 }
 @Test fun resumesAfterMissedStopWithoutRewindingOrTakingOppositeRoad(){
  val route=stops+CachedStop("four","v","up",4,"Fourth",null,null,null,23.003,72.003)
  val previous=event("before",23.0021,72.0021,time=10000)
  val current=event("after",23.00235,72.00235,time=15000)
  assertEquals(3,recoveredStopSequence(previous,current,route,2))
  assertEquals(true,shouldAnnounce(previous,current,route[2],route[3]))
  assertEquals(2,recoveredStopSequence(current,previous.copy(recordedAt=20000),route,2))
  assertEquals(2,recoveredStopSequence(previous,current.copy(accuracy=90f),route,2))
 }
 @Test fun recoversAroundRoadBendButNotFromDistantParallelRoad(){
  val bend=listOf(stops[0],stops[1],stops[2].copy(latitude=23.001,longitude=72.011))
  val before=event("before",23.0021,72.0085,time=10000)
  val after=event("after",23.0020,72.0090,time=15000)
  assertEquals(2,recoveredStopSequence(before,after,bend,1))
  assertEquals(1,recoveredStopSequence(before.copy(latitude=23.0051),after.copy(latitude=23.0050),bend,1))
 }
 @Test fun terminalPassageRequiresAccurateOutwardCrossing(){
  val route=(0..3).map{index->CachedStop("s$index","v","up",index+1,"Stop $index",null,null,null,0.0,index*.001)}
  assertEquals(4,recoveredStopSequence(event("a",0.0,.0028,time=10000),event("b",0.0,.00305,time=15000),route,3))
  assertEquals(3,recoveredStopSequence(event("a",0.0,.0026,time=10000),event("b",0.0,.0028,time=15000),route,3))
  assertEquals(3,recoveredStopSequence(event("a",0.0,.00305,time=10000),event("b",0.0,.0028,time=15000),route,3))
  assertEquals(3,recoveredStopSequence(event("a",0.0,.0028,time=10000),event("b",.002,.00305,time=15000),route,3))
  assertEquals(3,recoveredStopSequence(event("a",0.0,.0028,time=10000),event("b",0.0,.00305,accuracy=80f,time=15000),route,3))
 }
 private fun event(id:String,lat:Double,lon:Double,speed:Float=8f,accuracy:Float=8f,time:Long=10000L)=
  GpsEvent(id,"trip",id.length.toLong(),lat,lon,accuracy,speed,time)
 @Test fun announcesOnAccurateApproachAboutFifteenSecondsAway(){
  val from=stops[0];val next=stops[1]
  val previous=event("one",23.00005,72.00005,time=5000)
  val current=event("two",23.00030,72.00030,time=10000)
  assertEquals(true,shouldAnnounce(previous,current,from,next))
  assertEquals(false,shouldAnnounce(previous,current.copy(accuracy=60f),from,next))
  assertEquals(false,shouldAnnounce(current,previous.copy(recordedAt=15000),from,next))
  assertEquals(true,shouldAnnounce(previous,current.copy(speed=0.5f),from,next))
  assertEquals(false,shouldAnnounce(previous,current,stops[2],next))
 }
 @Test fun announcesBeforeFirstStopAndOnCurvedApproach(){
  val previous=event("before",22.9990,71.9990,time=5000)
  val current=event("near",22.9993,71.9993,time=10000)
  assertEquals(true,shouldAnnounce(previous,current,null,stops[0]))
  assertEquals(false,shouldAnnounce(current,previous.copy(recordedAt=15000),null,stops[0]))
 }
 @Test fun doesNotAnnounceWithStaleOrImpreciseFixes(){
  val previous=event("old",23.00005,72.00005,time=5000)
  val current=event("new",23.00030,72.00030,time=10000)
  assertEquals(false,shouldAnnounce(previous,current.copy(recordedAt=65000),stops[0],stops[1]))
  assertEquals(false,shouldAnnounce(previous,current.copy(accuracy=70f),stops[0],stops[1]))
 }
}
