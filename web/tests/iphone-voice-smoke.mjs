import assert from 'node:assert/strict';
import {chromium} from 'playwright-core';

const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',args:['--no-sandbox']});
try{
 const page=await browser.newPage();
 const errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.addInitScript(()=>{
  localStorage.setItem('gm-iphone-test-token','pilot-test-token');
  Object.defineProperty(navigator,'geolocation',{configurable:true,value:{
   watchPosition:callback=>{window.__emitGps=longitude=>callback({coords:{latitude:23,longitude,accuracy:5,speed:8},timestamp:Date.now()});return 1},
   clearWatch:()=>{},
   getCurrentPosition:callback=>setTimeout(()=>callback({coords:{latitude:23,longitude:72.003,accuracy:800,speed:0},timestamp:Date.now()}),50)
  }});
  class Utterance{constructor(text){this.text=text;this.onend=null;this.onerror=null}}
  Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:Utterance});
  Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{
   getVoices:()=>[{lang:'en-IN',name:'English'},{lang:'hi-IN',name:'Hindi'},{lang:'mr-IN',name:'Marathi'}],
   cancel:()=>{},speak:utterance=>setTimeout(()=>utterance.onend?.(),0)
  }});
 });
 const stops=[{id:'s1',sequence:1,name:'Station',name_hi:'स्टेशन',name_mr:'स्थानक',name_gu:'સ્ટેશન',latitude:23,longitude:72},
              {id:'s2',sequence:2,name:'Market',name_hi:'बाज़ार',name_mr:'बाजार',name_gu:'બજાર',latitude:23,longitude:72.01}];
 await page.route('**/api/device/**',route=>{
  const path=new URL(route.request().url()).pathname;
  const data=path.endsWith('/me')?{workspace:'example',device_id:'d1',name:'Pilot',bus_name:'Bus 1',registration:'BUS-001',platform:'iphone_web',last_sequence:0}:
    path.endsWith('/route-candidates')?[{id:'r1',version_id:'v1',up:stops,down:[...stops].reverse().map((stop,i)=>({...stop,sequence:i+1}))}]:
    path.endsWith('/routes')?[{id:'r1',name:'City',code:'CITY',version_id:'v1'}]:
    path.endsWith('/routes/r1')?{route:{id:'r1',name:'City',code:'CITY',version_id:'v1'},version_id:'v1',up:stops,down:[...stops].reverse().map((stop,i)=>({...stop,sequence:i+1})),announcement_languages:['en','hi','mr','gu']}:
    path.endsWith('/announcement-settings')?{languages:['en','hi','mr','gu']}:
    path.endsWith('/trips/active')?{trip:null}:
    path.endsWith('/locations')?{accepted:1}:{};
  return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
 });
 await page.goto((process.env.SMARTBUS_BASE_URL||'http://localhost:3000')+'/device-test',{waitUntil:'domcontentloaded'});
 await page.getByRole('heading',{name:'iPhone Bus Test'}).waitFor();
 await page.getByRole('button',{name:'Start GPS & detect route'}).click();
 await page.evaluate(()=>window.__emitGps(72.003));
 await page.waitForTimeout(2200);
 await page.evaluate(()=>window.__emitGps(72.004));
 await page.getByText(/City · UP/).waitFor();
 await page.getByRole('button',{name:'Test announcement on this iPhone'}).click();
 await page.getByText(/Audio status: Partial · system voices only/).waitFor();
 await page.getByText(/System voices are unavailable here for: ગુજરાતી/).waitFor();
 assert.deepEqual(errors,[]);
 console.log('PASS iPhone partial voice test');
}finally{await browser.close()}
