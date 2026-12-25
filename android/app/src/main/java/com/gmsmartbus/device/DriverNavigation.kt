package com.gmsmartbus.device

import androidx.compose.foundation.background
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.roundToInt

private val deepGreen=Color(0xFF073B31)
private val brightGreen=Color(0xFF087E6C)

internal data class DriverTurn(val arrow:String,val instruction:String,val distance:String)

internal fun driverTurn(road:JSONObject?,nextStop:String):DriverTurn{
 val steps=road?.takeIf{it.optBoolean("available")}?.optJSONArray("steps")
 if(steps!=null){
  for(index in 0 until steps.length()){
   val step=steps.optJSONObject(index)?:continue
   val type=step.optString("type")
   if(type=="depart"||type=="arrive"||type.isBlank())continue
   val modifier=step.optString("modifier")
   val roadName=step.optString("road").takeUnless{it.isBlank()||it=="Unnamed road"}
   val action=when(modifier){
    "left"->"Turn left";"slight left"->"Keep left";"sharp left"->"Sharp left"
    "right"->"Turn right";"slight right"->"Keep right";"sharp right"->"Sharp right"
    "uturn"->"Make a U-turn";else->"Continue"
   }
   val arrow=when(modifier){"left","slight left","sharp left"->"↰";"right","slight right","sharp right"->"↱";"uturn"->"↶";else->"↑"}
   val metres=(0 until index).sumOf{steps.optJSONObject(it)?.optDouble("distance_m",0.0)?:0.0}
   val distance=if(metres>=1000)"%.1f km".format(metres/1000) else "${max(0,metres.roundToInt())} m"
   return DriverTurn(arrow,if(roadName==null)action else "$action onto $roadName",distance)
  }
 }
 return DriverTurn("↑","Continue toward $nextStop","Follow the assigned route")
}

@Composable
fun DriverNavigationDialog(latitude:Double?,longitude:Double?,speedMps:Float?,gpsFresh:Boolean,
 stops:List<CachedStop>,nextStop:CachedStop?,road:JSONObject?,bus:String,direction:String,satellite:Boolean,onSatelliteChange:(Boolean)->Unit,onDismiss:()->Unit){
 var follow by remember{mutableStateOf(true)}
 var tilted by remember{mutableStateOf(false)}
 var showStops by remember{mutableStateOf(false)}
 val usableRoad=road?.takeIf{gpsFresh&&it.optBoolean("available")}
 val cue=driverTurn(usableRoad,nextStop?.name?:"the route")
 val roadMetres=usableRoad?.optDouble("distance_m",Double.NaN)?.takeIf{it.isFinite()&&it>=0}
 val etaSeconds=usableRoad?.optDouble("duration_s",Double.NaN)?.takeIf{it.isFinite()&&it>=0}
 val directMetres=if(gpsFresh&&latitude!=null&&longitude!=null&&nextStop!=null)
  distanceMeters(latitude,longitude,nextStop.latitude,nextStop.longitude) else null
 Dialog(onDismissRequest=onDismiss,properties=DialogProperties(usePlatformDefaultWidth=false)){
  Box(Modifier.fillMaxSize().background(Color(0xFFE9EEF0))){
   NavigationMap(if(gpsFresh)latitude else null,if(gpsFresh)longitude else null,stops,usableRoad,
    nextStop,follow,tilted,satellite,Modifier.fillMaxSize())
   Column(Modifier.align(Alignment.TopCenter).fillMaxWidth().statusBarsPadding().padding(12.dp),
    verticalArrangement=Arrangement.spacedBy(10.dp)){
    Card(colors=CardDefaults.cardColors(containerColor=deepGreen),shape=RoundedCornerShape(22.dp),
     elevation=CardDefaults.cardElevation(8.dp)){
     Row(Modifier.fillMaxWidth().padding(16.dp),horizontalArrangement=Arrangement.spacedBy(14.dp),verticalAlignment=Alignment.CenterVertically){
      Text(cue.arrow,color=Color.White,style=MaterialTheme.typography.displayMedium,fontWeight=FontWeight.Bold)
      Column(Modifier.weight(1f)){
       Text(cue.distance,color=Color(0xFFB9F3D0),style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)
       Text(cue.instruction,color=Color.White,style=MaterialTheme.typography.titleLarge,fontWeight=FontWeight.Bold,
        maxLines=2,overflow=TextOverflow.Ellipsis)
      }
      TextButton(onClick=onDismiss){Text("Close",color=Color.White)}
     }
    }
    Surface(color=Color.White.copy(alpha=.96f),shape=RoundedCornerShape(14.dp),shadowElevation=4.dp){
     Text("$bus  ·  ${if(direction=="down")"RETURN" else if(direction=="up")"OUTBOUND" else "LOCATING ROUTE"}  ·  ${if(gpsFresh)"GPS LIVE" else "GPS WAITING"}",
      modifier=Modifier.padding(horizontal=14.dp,vertical=10.dp),color=deepGreen,
      style=MaterialTheme.typography.labelMedium,fontWeight=FontWeight.Bold)
    }
   }
   Column(Modifier.align(Alignment.CenterEnd).padding(end=12.dp),verticalArrangement=Arrangement.spacedBy(10.dp)){
    FilledTonalButton(onClick={showStops=!showStops}){Text(if(showStops)"Map" else "Stops")}
    FilledTonalButton(onClick={follow=true}){Text("My location")}
    FilledTonalButton(onClick={follow=false}){Text("Explore")}
    FilledTonalButton(onClick={tilted=!tilted}){Text(if(tilted)"2D" else "3D")}
    if(satelliteAvailable)FilledTonalButton(onClick={onSatelliteChange(!satellite)}){Text(if(satellite)"Street" else "Satellite")}
   }
   if(showStops)Card(Modifier.align(Alignment.CenterStart).fillMaxWidth(.72f).padding(start=12.dp),
    colors=CardDefaults.cardColors(containerColor=Color.White.copy(alpha=.98f)),shape=RoundedCornerShape(18.dp),
    elevation=CardDefaults.cardElevation(8.dp)){
    Column(Modifier.heightIn(max=300.dp).verticalScroll(androidx.compose.foundation.rememberScrollState()).padding(16.dp),
     verticalArrangement=Arrangement.spacedBy(9.dp)){
     Text("Route stops · ${if(direction=="down")"return" else "outbound"}",fontWeight=FontWeight.Bold,color=deepGreen)
     stops.forEach{stop->Text("${stop.sequence.toString().padStart(2,'0')}   ${stop.name}",
      color=if(stop.id==nextStop?.id)brightGreen else deepGreen,
      fontWeight=if(stop.id==nextStop?.id)FontWeight.Bold else FontWeight.Normal)}
    }
   }
   Card(Modifier.align(Alignment.BottomCenter).fillMaxWidth().navigationBarsPadding().padding(12.dp),
    colors=CardDefaults.cardColors(containerColor=Color.White),shape=RoundedCornerShape(22.dp),
    elevation=CardDefaults.cardElevation(8.dp)){
    Column(Modifier.fillMaxWidth().padding(18.dp),verticalArrangement=Arrangement.spacedBy(8.dp)){
     Text("NEXT STOP  ·  ${nextStop?.sequence ?: "—"}",color=brightGreen,
      style=MaterialTheme.typography.labelMedium,fontWeight=FontWeight.Bold)
     Text(nextStop?.name?:"Waiting for route direction",style=MaterialTheme.typography.titleLarge,
      fontWeight=FontWeight.Bold,color=deepGreen,maxLines=2,overflow=TextOverflow.Ellipsis)
     HorizontalDivider(color=Color(0xFFE3E9E8))
     Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.SpaceBetween){
      Column{Text("ROAD DISTANCE",style=MaterialTheme.typography.labelSmall,color=Color.Gray)
       Text(if(roadMetres==null)"—" else if(roadMetres>=1000)"%.1f km".format(roadMetres/1000) else "${roadMetres.roundToInt()} m",
        style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)}
      Column{Text("ETA · APPROX.",style=MaterialTheme.typography.labelSmall,color=Color.Gray)
       Text(if(etaSeconds==null)"—" else "${max(1,(etaSeconds/60).roundToInt())} min",
        style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)}
      Column{Text("SPEED",style=MaterialTheme.typography.labelSmall,color=Color.Gray)
       Text(if(!gpsFresh)"—" else "${max(0,((speedMps?:0f)*3.6).roundToInt())} km/h",
        style=MaterialTheme.typography.titleMedium,fontWeight=FontWeight.Bold)}
     }
     if(usableRoad==null)Text(if(!gpsFresh)"Waiting for a fresh GPS fix. Road guidance is paused."
      else "Road route unavailable. Stops remain visible; ${directMetres?.roundToInt()?:"—"} m straight-line to next stop.",
      style=MaterialTheme.typography.bodySmall,color=Color(0xFF8B5A16))
    }
   }
  }
 }
}
