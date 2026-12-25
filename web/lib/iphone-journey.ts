export type AudioAsset={url:string;sha256:string;duration_seconds:number;content_type:string};
export type Stop={id:string;sequence:number;name:string;name_hi:string|null;name_mr:string|null;name_gu:string|null;latitude:number;longitude:number;audio?:Record<string,AudioAsset>};
export type Fix={latitude:number;longitude:number;accuracy:number;speed:number;at:number};
export type RouteCandidate={id:string;version_id:string;up:Stop[];down:Stop[]};
export type JourneyMatch={routeId:string;versionId:string;direction:'up'|'down';completedSequence:number;nextStopId:string;score:number};

/** Use two fresh precise fixes to select a route segment and travel direction.
 * Overlapping/ambiguous routes return null; no stop is announced from a guess.
 * Stops are waypoints, so a road detour far from their straight line needs surveyed geometry.
 */
export function matchJourney(previous:Fix|null,current:Fix,routes:RouteCandidate[]):JourneyMatch|null{
 if(!previous||previous.accuracy>60||current.accuracy>40)return null;
 const seconds=(current.at-previous.at)/1000;
 if(seconds<2||seconds>45)return null;
 const metresPerLon=111320*Math.cos(current.latitude*Math.PI/180);
 const dx=(current.longitude-previous.longitude)*metresPerLon,dy=(current.latitude-previous.latitude)*111320;
 const movement=Math.hypot(dx,dy);
 if(movement<Math.max(12,current.accuracy*.8))return null;
 const matches:JourneyMatch[]=[];
 for(const route of routes)for(const direction of ['up','down'] as const){
  const stops=route[direction];
  if(stops.length>=2){
   const first=stops[0],second=stops[1];
   const ax=(second.longitude-first.longitude)*metresPerLon,ay=(second.latitude-first.latitude)*111320;
   const length=Math.hypot(ax,ay);
   const heading=length>=50?(dx*ax+dy*ay)/(movement*length):0;
   const distance=distanceMeters(current.latitude,current.longitude,first.latitude,first.longitude);
   const closing=distanceMeters(previous.latitude,previous.longitude,first.latitude,first.longitude)-distance;
   if(distance<=200&&closing>=Math.max(5,current.accuracy*.2)&&heading>=.55)
    matches.push({routeId:route.id,versionId:route.version_id,direction,completedSequence:0,nextStopId:first.id,score:distance+(1-heading)*100+30});
  }
  for(let i=0;i<stops.length-1;i++){
   const from=stops[i],to=stops[i+1];
   const ax=(to.longitude-from.longitude)*metresPerLon,ay=(to.latitude-from.latitude)*111320;
   const length=Math.hypot(ax,ay);
   if(length<50)continue;
   const heading=(dx*ax+dy*ay)/(movement*length);
   const endDistance=distanceMeters(current.latitude,current.longitude,to.latitude,to.longitude);
   const closing=distanceMeters(previous.latitude,previous.longitude,to.latitude,to.longitude)-endDistance;
   const nearStop=endDistance<=250&&closing>=Math.max(5,current.accuracy*.2)&&heading>=.45;
   if(heading<.72&&!nearStop)continue;
   const px=(current.longitude-from.longitude)*metresPerLon,py=(current.latitude-from.latitude)*111320;
   const progress=(px*ax+py*ay)/(length*length);
   if((progress<-.08||progress>1.08)&&!nearStop)continue;
   const cross=Math.abs(px*ay-py*ax)/length;
   if(cross>Math.min(180,Math.max(60,length*.12))&&!nearStop)continue;
   const score=cross+(1-heading)*100+Math.max(0,-progress,progress-1)*length;
   matches.push({routeId:route.id,versionId:route.version_id,direction,
    completedSequence:from.sequence,nextStopId:to.id,score});
   if(from.sequence>1&&distanceMeters(current.latitude,current.longitude,from.latitude,from.longitude)<=70&&heading>=.6&&progress<=.08)
    matches.push({routeId:route.id,versionId:route.version_id,direction,completedSequence:from.sequence-1,nextStopId:from.id,score:score-1});
  }
 }
 matches.sort((a,b)=>a.score-b.score);
 const best=matches[0];if(!best)return null;
 const rival=matches.find(candidate=>candidate.routeId!==best.routeId||candidate.direction!==best.direction);
 if(rival&&rival.score<best.score+Math.max(35,current.accuracy*1.5))return null;
 return best;
}

export function voiceCoverage(languages:string[],voices:{lang:string}[]){
 const playable=languages.filter(language=>voices.some(voice=>voice.lang.toLowerCase().split('-')[0]===language.toLowerCase()));
 return {playable,missing:languages.filter(language=>!playable.includes(language))};
}

export function distanceMeters(a:number,b:number,c:number,d:number){
 const latitude=(c-a)*Math.PI/180,longitude=(d-b)*Math.PI/180;
 const h=Math.sin(latitude/2)**2+Math.cos(a*Math.PI/180)*Math.cos(c*Math.PI/180)*Math.sin(longitude/2)**2;
 return 12742000*Math.asin(Math.min(1,Math.sqrt(h)));
}

export function nextStop(stops:Stop[],currentSequence:number){return stops.find(stop=>stop.sequence>currentSequence)||null}

export function reachedStop(fix:Fix,stop:Stop){return fix.accuracy<=35&&distanceMeters(fix.latitude,fix.longitude,stop.latitude,stop.longitude)<=40}

/** Recover missed stops from two accurate, forward-moving fixes on a route segment. */
export function recoveredSequence(previous:Fix|null,current:Fix,stops:Stop[],currentSequence:number){
 if(!previous||current.accuracy>35||previous.accuracy>60)return currentSequence;
 const elapsed=(current.at-previous.at)/1000;
 if(elapsed<2||elapsed>45)return currentSequence;
 const metresPerLon=111320*Math.cos(current.latitude*Math.PI/180);
 const movementX=(current.longitude-previous.longitude)*metresPerLon,movementY=(current.latitude-previous.latitude)*111320;
 const movement=Math.hypot(movementX,movementY);
 if(movement<8)return currentSequence;
 let recovered=currentSequence;
 for(let index=0;index<stops.length-1;index++){
  const from=stops[index],to=stops[index+1];
  if(from.sequence<=currentSequence)continue;
  const ax=(to.longitude-from.longitude)*metresPerLon,ay=(to.latitude-from.latitude)*111320;
  const length2=ax*ax+ay*ay;
  if(length2<2500)continue;
  const px=(current.longitude-from.longitude)*metresPerLon,py=(current.latitude-from.latitude)*111320;
  const progress=(px*ax+py*ay)/length2;
  const cross=Math.abs(px*ay-py*ax)/Math.sqrt(length2);
  const heading=(movementX*ax+movementY*ay)/(movement*Math.sqrt(length2));
  const onCorridor=progress>=.15&&progress<=1.15&&cross<=Math.max(45,current.accuracy*2)&&heading>=.5;
  const fromDistance=distanceMeters(current.latitude,current.longitude,from.latitude,from.longitude);
  const toDistance=distanceMeters(current.latitude,current.longitude,to.latitude,to.longitude);
  const oldFrom=distanceMeters(previous.latitude,previous.longitude,from.latitude,from.longitude);
  const oldTo=distanceMeters(previous.latitude,previous.longitude,to.latitude,to.longitude);
  const aroundBend=cross<=Math.min(300,Math.max(120,Math.sqrt(length2)*.25))&&toDistance<=Math.min(1500,Math.sqrt(length2)*.6)&&fromDistance>toDistance+Math.max(30,current.accuracy*2)&&fromDistance-oldFrom>=3&&oldTo-toDistance>=3;
  if(onCorridor||aroundBend)recovered=Math.max(recovered,from.sequence);
 }
 if(stops.length>=2&&recovered===stops.at(-1)!.sequence-1){
  const from=stops.at(-2)!,to=stops.at(-1)!;
  const ax=(to.longitude-from.longitude)*metresPerLon,ay=(to.latitude-from.latitude)*111320;
  const length2=ax*ax+ay*ay;
  if(length2>=2500){
   const px=(current.longitude-from.longitude)*metresPerLon,py=(current.latitude-from.latitude)*111320;
   const oldPx=(previous.longitude-from.longitude)*metresPerLon,oldPy=(previous.latitude-from.latitude)*111320;
   const progress=(px*ax+py*ay)/length2,oldProgress=(oldPx*ax+oldPy*ay)/length2;
   const cross=Math.abs(px*ay-py*ax)/Math.sqrt(length2);
   const heading=(movementX*ax+movementY*ay)/(movement*Math.sqrt(length2));
   if(oldProgress<1&&progress>=1&&progress<=1.15&&cross<=Math.max(35,current.accuracy*1.5)&&
      heading>=.7&&distanceMeters(current.latitude,current.longitude,to.latitude,to.longitude)<=150)
    recovered=to.sequence;
  }
 }
 return recovered;
}

export function approach(previous:Fix|null,current:Fix,from:Stop|null,next:Stop,leadSeconds=17){
 if(!previous||current.accuracy>40||previous.accuracy>60)return null;
 const elapsed=(current.at-previous.at)/1000;
 if(elapsed<2||elapsed>45||current.speed>40||previous.speed>40)return null;
 const distance=distanceMeters(current.latitude,current.longitude,next.latitude,next.longitude);
 const oldDistance=distanceMeters(previous.latitude,previous.longitude,next.latitude,next.longitude);
 const closing=oldDistance-distance;
 if(closing<Math.max(3,current.accuracy*.15))return null;
 const closingSpeed=closing/elapsed,reportedSpeed=current.speed>=1.2?current.speed:closingSpeed;
 if(closingSpeed<1.2||reportedSpeed>40)return null;
 const speed=closingSpeed*.7+reportedSpeed*.3;
 const triggerDistance=Math.min(650,Math.max(55,speed*(leadSeconds+4)));
 if(distance>triggerDistance||distance<Math.max(12,current.accuracy*.5))return null;
 const eta=distance/speed;
 if(eta>leadSeconds)return null;
 if(from){
  const metresPerLon=111320*Math.cos(current.latitude*Math.PI/180);
  const ax=(next.longitude-from.longitude)*metresPerLon,ay=(next.latitude-from.latitude)*111320;
  const routeLength=Math.hypot(ax,ay);
  if(routeLength>=5){
   const dx=(current.longitude-previous.longitude)*metresPerLon,dy=(current.latitude-previous.latitude)*111320;
   const travel=Math.hypot(dx,dy);
   if(travel<3||(dx*ax+dy*ay)/(travel*routeLength)<-.15)return null;
  }
 }
 return {distance,eta};
}

export function announcementText(stop:Stop,language:string){
 switch(language){
  case 'hi':return `अगला स्टॉप: ${stop.name_hi||stop.name}। कृपया उतरने के लिए तैयार रहें।`;
  case 'mr':return `पुढील थांबा: ${stop.name_mr||stop.name}. कृपया उतरण्यासाठी तयार राहा.`;
  case 'gu':return `આગળનું સ્ટોપ: ${stop.name_gu||stop.name}. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.`;
  default:return `Next stop: ${stop.name}. Please prepare to alight.`;
 }
}
