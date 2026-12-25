import test from 'node:test';
import assert from 'node:assert/strict';
import {approach,distanceMeters,nextStop,reachedStop,recoveredSequence,announcementText,voiceCoverage,matchJourney} from '../lib/iphone-journey.ts';

const stop={id:'stop-1',sequence:1,name:'Station',name_hi:'स्टेशन',name_mr:'स्थानक',name_gu:'સ્ટેશન',latitude:0,longitude:0};
const earlier={latitude:0,longitude:-.0015,accuracy:5,speed:7,at:10000};
const now={latitude:0,longitude:-.00095,accuracy:5,speed:7,at:20000};

test('GPS picks the route and return direction, including a mid-route start',()=>{
 const points=[0,.01,.02,.03].map((longitude,i)=>({...stop,id:`s${i}`,sequence:i+1,longitude}));
 const routes=[{id:'route-1',version_id:'v1',up:points,down:points.toReversed().map((point,i)=>({...point,sequence:i+1}))},
  {id:'route-2',version_id:'v2',up:points.map(point=>({...point,latitude:.02})),down:[]}];
 const forward=matchJourney({...earlier,longitude:.013,at:10000},{...now,longitude:.014,at:20000},routes);
 assert.equal(forward?.routeId,'route-1');assert.equal(forward?.direction,'up');assert.equal(forward?.nextStopId,'s2');
 const reverse=matchJourney({...earlier,longitude:.017,at:10000},{...now,longitude:.016,at:20000},routes);
 assert.equal(reverse?.direction,'down');assert.equal(reverse?.nextStopId,'s1');
 const joinAtB=matchJourney({...earlier,longitude:.0096,at:10000},{...now,longitude:.0101,at:20000},routes);
 assert.equal(joinAtB?.direction,'up');assert.equal(joinAtB?.nextStopId,'s1');assert.equal(joinAtB?.completedSequence,1);
 const returnAtB=matchJourney({...earlier,longitude:.0104,at:10000},{...now,longitude:.0099,at:20000},routes);
 assert.equal(returnAtB?.direction,'down');assert.equal(returnAtB?.nextStopId,'s1');assert.equal(returnAtB?.completedSequence,2);
 assert.equal(matchJourney({...earlier,longitude:.013,at:10000},{...now,longitude:.014,accuracy:80,at:20000},routes),null);
 assert.equal(matchJourney({...earlier,longitude:.013,at:10000},{...now,longitude:.01301,at:20000},routes),null);
 assert.equal(matchJourney({...earlier,longitude:.013,at:10000},{...now,longitude:.014,at:20000},[routes[0],{...routes[0],id:'overlap'}]),null);
 const first=matchJourney({...earlier,longitude:-.0018,at:10000},{...now,longitude:-.0014,at:20000},routes);
 assert.equal(first?.direction,'up');assert.equal(first?.nextStopId,'s0');
 const bend=matchJourney({...earlier,latitude:.002,longitude:.0088,at:10000},
  {...now,latitude:.002,longitude:.0095,at:20000},routes);
 assert.equal(bend?.nextStopId,'s1');
});

test('approach announces about 15 seconds ahead only while closing on the next stop',()=>{
 const result=approach(earlier,now,null,stop);
 assert.ok(result&&result.eta>=14&&result.eta<=17);
 assert.equal(approach(now,earlier,null,stop),null);
 assert.equal(approach(earlier,{...now,accuracy:80},null,stop),null);
});

test('stop progress never skips ahead to a later nearby stop',()=>{
 const second={...stop,id:'stop-2',sequence:2};
 assert.equal(nextStop([stop,second],0)?.id,'stop-1');
 assert.equal(nextStop([stop,second],1)?.id,'stop-2');
 assert.equal(reachedStop({...now,latitude:0,longitude:0,accuracy:5},stop),true);
 assert.ok(distanceMeters(0,0,0,.001)>100);
});

test('company language uses localized stop names',()=>{
 assert.equal(announcementText(stop,'mr'),'पुढील थांबा: स्थानक. कृपया उतरण्यासाठी तयार राहा.');
 assert.equal(announcementText(stop,'gu'),'આગળનું સ્ટોપ: સ્ટેશન. કૃપા કરીને ઊતરવા માટે તૈયાર રહો.');
});

test('a resumed trip advances past a missed stop only while moving along its route',()=>{
 const stops=['A','B','C','D'].map((name,index)=>({...stop,id:name,name,sequence:index+1,longitude:index*.001}));
 const previous={latitude:0,longitude:.0021,accuracy:6,speed:8,at:10000};
 const current={...previous,longitude:.00235,at:15000};
 assert.equal(recoveredSequence(previous,current,stops,2),3);
 assert.equal(nextStop(stops,recoveredSequence(previous,current,stops,2))?.name,'D');
 assert.ok(approach(previous,current,stops[2],stops[3]));
 assert.equal(recoveredSequence(current,previous,stops,2),2);
 assert.equal(recoveredSequence(previous,{...current,latitude:.003},stops,2),2);
 assert.equal(recoveredSequence(previous,{...current,accuracy:90},stops,2),2);
});

test('recovery tolerates a road bend but rejects a distant parallel road',()=>{
 const stops=[{...stop,sequence:1},{...stop,id:'C',sequence:2},{...stop,id:'D',sequence:3,longitude:.01}];
 const previous={latitude:.0011,longitude:.0075,accuracy:6,speed:8,at:10000};
 const current={...previous,latitude:.001,longitude:.008,at:15000};
 assert.equal(recoveredSequence(previous,current,stops,1),2);
 assert.equal(recoveredSequence({...previous,latitude:.0041},{...current,latitude:.004},stops,1),1);
});

test('last stop is recovered after a precise outward crossing, not a nearby U-turn',()=>{
 const stops=[0,.001,.002,.003].map((longitude,index)=>({...stop,id:`s${index}`,sequence:index+1,longitude}));
 const before={latitude:0,longitude:.0028,accuracy:6,speed:7,at:10000};
 const passed={...before,longitude:.00305,at:15000};
 assert.equal(recoveredSequence(before,passed,stops,3),4);
 assert.equal(recoveredSequence({...before,longitude:.0026},{...passed,longitude:.0028},stops,3),3);
 assert.equal(recoveredSequence(passed,{...before,at:20000},stops,3),3);
 assert.equal(recoveredSequence(before,{...passed,latitude:.002},stops,3),3);
 assert.equal(recoveredSequence(before,{...passed,accuracy:80},stops,3),3);
});

test('an unavailable Gujarati voice does not block supported iPhone languages',()=>{
 const coverage=voiceCoverage(['en','hi','mr','gu'],[{lang:'en-IN'},{lang:'hi-IN'},{lang:'mr-IN'}]);
 assert.deepEqual(coverage.playable,['en','hi','mr']);
 assert.deepEqual(coverage.missing,['gu']);
 assert.deepEqual(voiceCoverage(['gu'],[]),{playable:[],missing:['gu']});
});
