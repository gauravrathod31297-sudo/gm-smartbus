import { createRequire } from 'node:module';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import { chromium } from 'playwright-core';

const base = process.env.SMARTBUS_BASE_URL || 'http://localhost:3000';
const axePath = createRequire(import.meta.url).resolve('axe-core/axe.min.js');
const browser = await chromium.launch({ headless: true, executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome', args: ['--no-sandbox'] });
const permissions = ['dashboard.read','clients.read','clients.write','users.read','users.write','roles.read','roles.write','fleet.read','fleet.write','routes.read','routes.write','tracking.read','reports.read','audit.read','settings.write','licences.read','announcements.read','announcements.write','notifications.read'];
const sizes = [{name:'desktop',width:1440,height:900},{name:'tablet',width:820,height:1180},{name:'mobile',width:390,height:844}];
const responses = {
  '/settings/branding': {display_name:'GM SmartBus',accent_color:'#059669',support_email:null},
  '/dashboard': {counts:{clients:1,users:2,roles:5,buses:1,drivers:1,devices:1,sessions:1},insights:{active_clients:1,pending_clients:0,suspended_clients:0,pending_applications:0,ready_buses:0,needs_setup:1,online_devices:1,active_trips:0,routes:1,stops:2}},
  '/clients': [{id:'c1',name:'Example Company',code:'example',admin_email:'owner@example.invalid',status:'active',plan:'Trial',max_users:25,licence_expires_at:'2026-12-01T00:00:00Z'}],
  '/clients/c1/admins': [{id:'a1',name:'Company Owner',email:'owner@example.invalid'}],
  '/fleet/summary': {buses:1,drivers:1,devices:1},
  '/fleet/buses/analytics': {total:1,active:1,maintenance:0,inactive:0,with_route:0,with_driver:0,with_device:0,ready:0,needs_setup:1,online:0,trips_running:0,active_seats:40},
  '/fleet/resources/analytics': {drivers:{total:1,available:1,assigned:0,expiring_soon:0,expired:0},devices:{total:1,active:1,assigned:0,online:1,gps_recent:0,awaiting_activation:0}},
  '/fleet/buses': [{id:'b1',name:'Test bus',registration:'TEST-001',capacity:40,status:'active',driver_name:null,device_name:null}],
  '/fleet/drivers': [], '/fleet/devices': [], '/fleet/locations': [], '/fleet/live-routes': [], '/fleet/map-stops': [], '/routes': [], '/stops': [], '/roles/assignable': [{id:'r1',name:'Operator',permissions:[],system:true}], '/roles': [], '/users': [],
  '/applications': [], '/mail': [], '/audit': [], '/sessions': [], '/search': [],
  '/deployment': {android:null,linux:null}, '/deployment/recipients': [], '/deployment/device-security': {configured:false},
  '/settings/smtp': {configured:false,host:'',port:587,username:'',sender:''},
  '/settings/announcements': {languages:['en','hi','mr','gu']}, '/notifications/preferences': {email_notifications:false,trip_alerts:false,device_alerts:false},
  '/notifications/events': [], '/licence': {plan:'Trial',max_users:25,licence_expires_at:'2026-12-01T00:00:00Z',active_users:2,available_seats:23,days_remaining:55,valid:true,portfolio:{total:1,valid:1,expiring:0,expired:0}},
  '/licence/clients': [{id:'c1',name:'Example Company',code:'example',status:'active',plan:'Trial',max_users:25,licence_expires_at:'2026-12-01T00:00:00Z'}],
  '/reports/gps': [], '/reports/trips': [], '/reports/device-events': [], '/reports/announcements': [],
};
// Sections are in the rail (computer) or the dock (phone); the pages of a section are its tabs.
const SECTION={Overview:'Overview',Buses:'Fleet',Drivers:'Fleet',Devices:'Fleet','Complete setup':'Fleet','Live tracking':'Routes','Routes & stops':'Routes',Announcements:'Routes',Users:'People',Roles:'People',Sessions:'People',Reports:'Insights','Audit logs':'Insights',Applications:'Platform',Clients:'Platform','Email delivery':'Platform',Branding:'Settings',SMTP:'Settings',Notifications:'Settings',Licence:'Settings',Downloads:'Settings'};
async function openPage(page,name){
  const sections=page.getByRole('navigation',{name:'Sections'}),direct=sections.getByRole('button',{name:SECTION[name],exact:true});
  if(await direct.isVisible())await direct.click();
  else{
    await sections.getByRole('button',{name:'More'}).click();
    await page.getByRole('dialog',{name:'All pages'}).getByRole('button',{name}).click();
  }
  await page.getByRole('navigation',{name:'Pages in '+SECTION[name]}).getByRole('button',{name,exact:true}).click();
  await page.getByRole('heading',{level:1,name}).waitFor();
}
// Independent parts, four at a time; each has its own browser context.
const parts=[];
  for (const size of [sizes[0], sizes[2]]) parts.push(async()=>{
    const context=await browser.newContext({viewport:size});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/api/**',route=>{const path=new URL(route.request().url()).pathname;
      const payload=path==='/api/auth/challenge'?{workspace:'example',challenge_id:'c1'}:path==='/api/auth/verify'?{ok:true}:{detail:'Unauthenticated'};
      return route.fulfill({status:path==='/api/auth/challenge'||path==='/api/auth/verify'?200:401,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'domcontentloaded'});
    await page.getByRole('heading',{name:'Welcome back'}).waitFor();
    await page.getByRole('tab',{name:'New company'}).click();
    await page.getByRole('heading',{name:'Create a company account'}).waitFor();
    await page.getByRole('tab',{name:'Sign in'}).click();
    await page.getByRole('button',{name:'Forgot the password?'}).click();
    await page.getByRole('heading',{name:'Reset your password'}).waitFor();
    await page.getByRole('textbox',{name:'Email address'}).fill('owner@example.invalid');
    await page.getByRole('button',{name:'Send reset email'}).click();
    await page.getByLabel('8-digit reset code').fill('12345678');
    await page.getByLabel('New password (14+ characters)').fill('Updated-secret-12345');
    await page.getByLabel('Repeat new password').fill('Updated-secret-12345');
    await page.getByRole('button',{name:'Save new password'}).click();
    await page.getByText('Password reset. Sign in with your new password').waitFor();
    if(process.env.CHECK_A11Y==='1'){
      await page.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished))); // colours are measured when nothing fades any more
      await page.addScriptTag({path:axePath});
      const violations=await page.evaluate(async()=> (await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id));
      assert.deepEqual(violations,[],`login/${size.name}: accessibility violations`);
    }
    console.log(`PASS login ${size.name}`);
    await context.close();
  });
  for (const role of ['platform','client']) for (const size of sizes) parts.push(async()=>{
    const context = await browser.newContext({viewport:size});
    const page = await context.newPage();
    const errors=[];
    const writes=[];
    page.on('pageerror', error=>errors.push(error.message));
    await page.route('**/api/**', async route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      if(route.request().method()!=='GET') writes.push({path,method:route.request().method(),body:route.request().postDataJSON()});
      const payload=path==='/auth/me' ? {id:'u1',name:role==='platform'?'Platform Admin':'Client Admin',email:'test@example.invalid',role:role==='platform'?'Super Admin':'Client Admin',code:role==='platform'?'platform':'example',csrf:'smoke',permissions} : (responses[path] ?? []);
      await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'networkidle'});
    await page.getByRole('heading',{level:1,name:'Overview'}).waitFor();
    await page.getByRole('region',{name:'Workspace analytics'}).waitFor();
    if(role==='client'&&process.env.SMARTBUS_SCREENSHOT_DIR)await page.screenshot({path:`${process.env.SMARTBUS_SCREENSHOT_DIR}/client-${size.name}.png`,fullPage:true});
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    assert.ok(overflow<=2,`${role}/${size.name}: page overflows by ${overflow}px`);
    if(role==='platform') {
      await openPage(page,'Clients');
      await page.getByText('Example Company').waitFor();
      assert.equal(await page.getByText('Client workspace').count(),0);
      if(size.name==='desktop'){
        await page.getByRole('button',{name:'Edit company Example Company'}).click();
        await page.getByLabel('Company name').fill('Renamed Company');
        await page.getByRole('button',{name:'Save changes'}).click();
        assert.ok(writes.some(w=>w.path==='/clients/c1'&&w.method==='PATCH'&&w.body.name==='Renamed Company'));
        await page.getByRole('button',{name:'Reset client admin password for Example Company'}).click();
        await page.getByRole('dialog',{name:'Reset client administrator password'}).getByRole('combobox').selectOption('a1');
        await page.getByRole('button',{name:'Send reset email'}).click();
        assert.ok(writes.some(w=>w.path==='/clients/c1/admins/a1/reset'&&w.method==='POST'));
        await page.keyboard.press('Escape');
        await openPage(page,'Users');
        await page.getByRole('button',{name:'Invite user'}).click();
        await page.getByRole('heading',{name:'Invite a team member'}).waitFor();
        await page.getByLabel('Full name').fill('Smoke Operator');
        await page.getByLabel('Email address').fill('smoke@example.invalid');
        await page.getByLabel('Role').selectOption('r1');
        await page.getByRole('button',{name:'Save changes'}).click();
        assert.ok(writes.some(w=>w.path==='/invitations'&&w.method==='POST'&&w.body.email==='smoke@example.invalid')); 
      }
    } else {
      await openPage(page,'Buses');
      await page.getByText('Test bus').waitFor();
      await page.getByRole('region',{name:'Bus operations analytics'}).waitFor();
      if(size.name==='mobile'){
        const table=page.getByRole('region',{name:'Buses records; scroll horizontally to see all columns'});
        await table.hover();
        await page.mouse.wheel(0,550);
        assert.ok(await table.evaluate(el=>el.scrollLeft)>0,'bus table should scroll horizontally with a mouse wheel');
        assert.equal(await page.getByRole('button',{name:'Scroll table right'}).count(),1);
      }
      assert.equal(await page.getByRole('button',{name:'Manage Test bus'}).count(),1);
      assert.equal(await page.getByRole('button',{name:'Assign Test bus'}).count(),0);
      await page.getByRole('button',{name:'Add bus'}).click();
      await page.getByRole('dialog').getByRole('heading',{name:'Add bus'}).waitFor();
      if(size.name==='desktop'){
        await page.getByRole('dialog').getByLabel('Name').fill('Smoke bus');
        await page.getByRole('dialog').getByLabel('Registration number').fill('SMOKE-001');
        await page.getByRole('dialog').getByRole('button',{name:'Save changes'}).click();
        assert.ok(writes.some(w=>w.path==='/fleet/buses'&&w.method==='POST'&&w.body.registration==='SMOKE-001'));
        await page.getByRole('checkbox',{name:'Select all records on this page'}).check();
        await page.getByRole('button',{name:'Delete selected'}).click();
        await page.getByRole('dialog').getByRole('heading',{name:/Delete 1 selected buses/}).waitFor();
      }
      assert.equal(await page.getByRole('button',{name:/Platform/}).count(),0);
      if(size.name==='desktop'){
        await page.keyboard.press('Escape');
        await openPage(page,'Routes & stops');
        await page.getByRole('button',{name:'Add stop'}).click();
        await page.getByRole('dialog').getByRole('heading',{name:'Add stop'}).waitFor();
      }
    }
    if(size.name==='desktop'){
      await page.keyboard.press('Escape');
      const destinations=role==='platform' ? ['Applications','Clients','Users','Roles','Complete setup','Buses','Drivers','Devices','Routes & stops','Live tracking','Reports','Downloads','Announcements','Audit logs','SMTP','Email delivery','Branding','Licence','Notifications','Sessions'] : ['Users','Roles','Complete setup','Buses','Drivers','Devices','Routes & stops','Live tracking','Reports','Downloads','Announcements','Audit logs','SMTP','Branding','Licence','Notifications','Sessions'];
      for(const target of destinations){
        await page.keyboard.press('Control+k');
        await page.getByRole('combobox',{name:'Find a page or record'}).fill(target);
        await page.keyboard.press('Enter');
        await page.getByRole('heading',{level:1,name:target}).waitFor();
        if(role==='client'&&(target==='Drivers'||target==='Devices'))await page.getByRole('region',{name:target+' analytics'}).waitFor();
        if(role==='client'&&target==='Announcements'){
          await page.getByRole('button',{name:'Move English down'}).click();
          await page.getByRole('button',{name:'Save playback order'}).click();
          assert.ok(writes.some(w=>w.path==='/settings/announcements'&&w.method==='PUT'&&w.body.languages[0]==='hi'));
        }
        if(target==='Licence')await page.getByText(role==='platform'?'Company renewals':'Seats available').waitFor();
      }
    }
    const after=await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth);
    assert.ok(after<=2,`${role}/${size.name}: content overflows by ${after}px`);
    assert.deepEqual(errors,[],`${role}/${size.name}: browser errors`);
    if(process.env.CHECK_A11Y==='1'){
      await page.evaluate(()=>Promise.allSettled(document.getAnimations().filter(a=>a.effect.getTiming().iterations!==Infinity).map(a=>a.finished))); // colours are measured when nothing fades any more
      await page.addScriptTag({path:axePath});
      const violations=await page.evaluate(async()=>{const axe=window.axe;return (await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>({id:v.id,impact:v.impact,nodes:v.nodes.slice(0,3).map(n=>n.target)}));});
      assert.deepEqual(violations,[],`${role}/${size.name}: accessibility violations`);
    }
    console.log(`PASS ${role} ${size.name}`);
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      const release={url:'https://downloads.example.invalid/gm-smartbus-android-0.7.11-pilot.apk',version:'0.7.11-pilot',sha256:'a'.repeat(64)};
      const payload=path==='/auth/me'?{id:'u1',name:'Client Admin',email:'test@example.invalid',role:'Client Admin',code:'example',csrf:'smoke',permissions}:path==='/deployment'?{android:release,linux:null}:path==='/fleet/devices'?[{id:'d1',name:'Bus phone',platform:'android',app_version:'0.7.10',bus_registration:'TEST-001'}]:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'networkidle'});
    await openPage(page,'Downloads');
    await page.getByRole('button',{name:'Release management'}).click();
    await page.getByRole('heading',{name:'Android update rollout'}).waitFor();
    await page.getByText('1 need update · 0 up to date · 0 version unknown').waitFor();
    await page.getByRole('link',{name:/Download latest Android APK · 0.7.11-pilot/}).waitFor();
    await page.getByRole('button',{name:'Refresh devices & release'}).click();
    await page.getByText('0.7.10 → 0.7.11-pilot').waitFor();
    console.log('PASS current Android update rollout');
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    const errors=[];
    const mapWorkerErrors=[];
    const workerResponses=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('console',message=>{if(message.type()==='error'&&message.text().includes('Worker failed to load'))mapWorkerErrors.push(message.text())});
    page.on('response',response=>{if(response.url().endsWith('/maplibre-gl-worker.mjs'))workerResponses.push(response.status())});
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      const extras={
        '/fleet/devices':[{id:'d1',name:'Tracker one',bus_registration:'TEST-001',connection_status:'online',gps_enabled:true}],
        '/fleet/locations':[{device_id:'d1',name:'Tracker one',registration:'TEST-001',latitude:23.0225,longitude:72.5714,speed_mps:7,recorded_at:new Date().toISOString()}],
        '/fleet/live-routes':[{trip_id:'t1',device_id:'d1',bus_id:'b1',direction:'down',route_name:'City route',route_code:'CITY',bus_registration:'TEST-001',stops:[{id:'s2',sequence:1,name:'Market stop',latitude:23.03,longitude:72.58},{id:'s1',sequence:2,name:'Central stop',latitude:23.02,longitude:72.57}]}],
        '/fleet/map-stops':[{id:'s1',name:'Central stop',latitude:23.02,longitude:72.57},{id:'s2',name:'Market stop',latitude:23.03,longitude:72.58}]
      };
      const payload=path==='/auth/me'?{id:'u1',name:'Client Admin',email:'test@example.invalid',role:'Client Admin',code:'example',csrf:'smoke',permissions}:(extras[path]??responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'domcontentloaded'});
    await page.getByRole('heading',{level:1,name:'Overview'}).waitFor();
    await openPage(page,'Live tracking');
    await page.getByRole('heading',{name:'Live fleet map'}).waitFor();
    // The button exists only when the build has a satellite address; then run with CHECK_SATELLITE=1.
    const satellite=process.env.CHECK_SATELLITE==='1';
    assert.equal(await page.getByRole('button',{name:'Satellite'}).count(),satellite?1:0);
    if(satellite){
     await page.getByRole('button',{name:'Satellite'}).click();
     assert.equal(await page.getByRole('button',{name:'Street map'}).getAttribute('aria-pressed'),'true');
    }
    await page.getByRole('button',{name:/TEST-001/}).click();
    await page.getByText('City route · DOWN · 2 stops').waitFor();
    await page.getByText('2 stops on map').waitFor();
    assert.equal(await page.getByRole('link',{name:'Open location ↗'}).count(),1);
    const directions=page.getByRole('link',{name:'Directions to Central stop ↗'});
    assert.equal(await directions.count(),1);
    assert.match(await directions.getAttribute('href'),/google\.com\/maps\/dir\/\?api=1/);
    const workerResponse=page.waitForResponse(response=>response.url().endsWith('/maplibre-gl-worker.mjs'),{timeout:10000});
    await page.getByRole('button',{name:'3D follow view'}).click();
    await page.getByRole('region',{name:'3D bus and stops map'}).waitFor();
    await page.getByRole('region',{name:'3D bus and stops map'}).locator('canvas').waitFor();
    if(satellite){
     await page.getByRole('button',{name:'Street map'}).click();
     assert.equal(await page.getByRole('button',{name:'Satellite'}).getAttribute('aria-pressed'),'false');
    }
    assert.equal((await workerResponse).status(),200,'3D map worker did not load');
    assert.deepEqual(workerResponses,[200],'3D map worker response missing');
    assert.deepEqual(mapWorkerErrors,[],'3D map worker errors');
    await page.getByRole('button',{name:'2D map'}).click();
    assert.deepEqual(errors,[],'live map browser errors');
    console.log('PASS selectable live bus map');
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);const posts=[];let signedIn=false;
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      if(route.request().method()==='POST')posts.push([path,route.request().postDataJSON()]);
      if(path==='/auth/verify'&&route.request().postDataJSON().token!=='123456')return route.fulfill({status:400,contentType:'application/json',body:'{"detail":"Invalid or expired code"}'});
      if(path==='/auth/verify')signedIn=true;
      if(path==='/auth/me'&&!signedIn)return route.fulfill({status:401,contentType:'application/json',body:'{"detail":"Sign in required"}'});
      const payload=path==='/auth/me'?{id:'u1',name:'Client Admin',email:'test@example.invalid',role:'Client Admin',code:'example',csrf:'smoke',permissions}:path==='/auth/login'?{workspace:'example',challenge_id:'c'+posts.length}:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base+'/#drivers',{waitUntil:'networkidle'});
    await page.getByLabel('Email address').fill('owner@example.invalid');
    await page.getByLabel('Password',{exact:true}).fill('Some-secret-12345');
    await page.getByRole('button',{name:'Show password'}).click();
    assert.equal(await page.getByLabel('Password',{exact:true}).getAttribute('type'),'text');
    await page.getByRole('button',{name:'Send login code'}).click();
    const code=page.getByLabel('6-digit login code');
    await code.fill('000 000');
    await page.getByRole('alert').getByText('Invalid or expired code').waitFor();
    assert.equal(await code.inputValue(),'','a wrong code is cleared');
    assert.ok(await page.getByRole('button',{name:/Send again in \d+ s/}).isDisabled());
    await code.pressSequentially('123456');
    await page.getByRole('heading',{level:1,name:'Drivers'}).waitFor(); // the last digit sends it, and the address is kept
    assert.equal(posts.filter(([path])=>path==='/auth/verify').length,2);
    await openPage(page,'Buses');
    assert.equal(new URL(page.url()).hash,'#buses');
    await page.goBack();
    await page.getByRole('heading',{level:1,name:'Drivers'}).waitFor();
    const look=()=>page.evaluate(()=>document.documentElement.dataset.look),before=await look();
    await page.getByRole('button',{name:'Light or dark'}).click();
    assert.notEqual(await look(),before);
    await page.reload({waitUntil:'networkidle'});
    assert.notEqual(await look(),before,'the look is remembered');
    console.log('PASS sign-in code, page addresses and look');
    await context.close();
  });
  for(const mode of ['platform','client']) parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[2]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      const payload=path==='/auth/me'?{id:'u1',name:'Wrong administrator',email:'wrong@example.invalid',role:mode==='platform'?'Client Admin':'Super Admin',code:mode==='platform'?'example':'platform',csrf:'smoke',permissions}:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(`${base}/?app=${mode}`,{waitUntil:'networkidle'});
    await page.getByRole('alert').getByText(mode==='platform'?'Use a Super Admin account in this app.':'Use a Client Admin account in this app.').waitFor();
    await page.getByText(mode==='platform'?'SUPER ADMIN CONSOLE':'CLIENT ADMIN CONSOLE').waitFor();
    assert.equal(await page.getByRole('tab',{name:'New company'}).count(),0);
    console.log(`PASS ${mode} app role gate`);
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);const writes=[];
    await page.route('**/api/**',route=>{
      const url=new URL(route.request().url());const path=url.pathname.replace(/^\/api/,'');
      if(path==='/quick-setup'&&route.request().method()==='POST'){writes.push(route.request().postDataJSON());return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({workspace:'example',bus_id:'b1',driver_id:'d1',device_id:'e1',route_id:'r1',activation_code:'TESTCODE1234',expires_at:'2099-12-31T00:00:00Z'})});}
      const payload=path==='/auth/me'?{id:'u1',name:'Client Admin',email:'test@example.invalid',role:'Client Admin',code:'example',csrf:'smoke',permissions}:path==='/stops/map-search'?[{name:'Searched place',address:'Example address',latitude:23.1111111111,longitude:72.2222222222}]:path==='/stops/resolve-link'?{latitude:23.2222222222,longitude:72.3333333333}:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'networkidle'});
    await openPage(page,'Complete setup');
    await page.getByLabel('Upload setup CSV').setInputFiles('public/complete-setup-sample.csv');
    await page.getByText('3 stops loaded in serial order.').waitFor();
    assert.equal(await page.getByLabel('English name').count(),3);
    assert.equal(await page.getByLabel('Latitude').first().inputValue(),'23.0225012345');
    await page.getByLabel('Search location for stop 1').fill('Station');
    await page.getByRole('button',{name:'Search place'}).first().click();
    await page.getByRole('button',{name:/Searched place/}).click();
    assert.equal(await page.getByLabel('Latitude').first().inputValue(),'23.1111111111');
    await page.getByLabel('Google Maps link for stop 1').fill('https://www.google.com/maps?q=23.2222222222,72.3333333333');
    const pinResponse=page.waitForResponse(response=>response.url().includes('/stops/resolve-link'));
    await page.getByRole('button',{name:'Use map pin'}).first().click();
    const pinResult=await pinResponse;
    assert.deepEqual(await pinResult.json(),{latitude:23.2222222222,longitude:72.3333333333});
    await page.waitForFunction(()=>[...document.querySelectorAll('label')].find(label=>label.textContent?.trim()==='Latitude')?.querySelector('input')?.value==='23.2222222222');
    assert.equal(await page.getByLabel('Latitude').first().inputValue(),'23.2222222222');
    await page.getByLabel('Upload setup CSV').setInputFiles('public/complete-setup-sample.csv');
    assert.equal(await page.getByRole('link',{name:'Download sample CSV'}).getAttribute('href'),'/complete-setup-sample.csv');
    const downloadPromise=page.waitForEvent('download');
    await page.getByRole('button',{name:'Export current setup CSV'}).click();
    const download=await downloadPromise;
    assert.equal(download.suggestedFilename(),'gm-smartbus-complete-setup.csv');
    assert.match(await readFile(await download.path(),'utf8'),/"First Stop","23\.0225012345"/);
    await page.getByRole('button',{name:'← Back'}).click();
    await page.getByRole('button',{name:'← Back'}).click();
    await page.locator('input[name="phone"]').fill('changed');
    await page.getByLabel('Upload setup CSV').setInputFiles(await download.path());
    await page.waitForFunction(()=>document.querySelector('input[name="phone"]')?.value==='+919000000000');
    assert.equal(await page.locator('input[name="phone"]').inputValue(),'+919000000000');
    await page.getByRole('button',{name:'Create and connect all'}).click();
    await page.getByText('Setup complete.').waitFor();
    assert.equal(writes.length,1);
    assert.deepEqual(writes[0].stops.map(stop=>stop.name),['First Stop','Second Stop','Last Stop']);
    assert.equal(writes[0].stops[0].latitude,23.0225012345);
    console.log('PASS complete setup CSV import and one-save flow');
    await context.close();
  });
  for(const action of ['update','rollback'])parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/api/**',route=>route.fulfill({status:401,contentType:'application/json',body:'{"detail":"Unauthenticated"}'}));
    await page.route('**/build-info.json*',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({id:'smoke-different-build',action})}));
    await page.goto(base,{waitUntil:'networkidle'});
    await page.getByRole('dialog',{name:action==='rollback'?'Dashboard rollback available':'Dashboard update available'}).waitFor();
    console.log(`PASS dashboard ${action} prompt`);
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[0]});
    const page=await context.newPage();page.setDefaultTimeout(12000);const writes=[];
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      if(path==='/deployment'&&route.request().method()==='PUT'){writes.push(route.request().postDataJSON());return route.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'});}
      const payload=path==='/auth/me'?{id:'u1',name:'Platform Admin',email:'test@example.invalid',role:'Super Admin',code:'platform',csrf:'smoke',permissions}:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'networkidle'});
    await page.getByRole('navigation',{name:'Sections'}).getByRole('button',{name:'Settings'}).click();
    const deploymentLoaded=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/deployment'&&response.request().method()==='GET');
    await page.getByRole('navigation',{name:'Pages in Settings'}).getByRole('button',{name:'Downloads'}).click();
    await deploymentLoaded;
    await page.getByRole('button',{name:'Release management'}).click();
    const form=page.locator('form').filter({has:page.getByRole('heading',{name:'Admin APK update & rollback'})});
    await form.getByRole('textbox',{name:'HTTPS download URL'}).first().fill('https://downloads.example.invalid/platform.apk');
    await form.getByRole('textbox',{name:'Version'}).first().fill('1.0.2');
    await form.getByRole('spinbutton',{name:'APK build code'}).first().fill('3');
    await form.getByRole('textbox',{name:'SHA-256 checksum'}).first().fill('a'.repeat(64));
    await form.getByRole('button',{name:'Publish admin APK releases'}).click();
    assert.equal(writes.length,1);
    assert.equal(writes[0].admin_platform.build_code,3);
    assert.equal(writes[0].admin_client,null);
    console.log('PASS admin APK rollout form');
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[1]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/api/**',route=>{
      const path=new URL(route.request().url()).pathname.replace(/^\/api/,'');
      const payload=path==='/auth/me'?{id:'u1',name:'Client Admin',email:'test@example.invalid',role:'Client Admin',code:'example',csrf:'smoke',permissions}:path==='/routes'?[{id:'route-1',name:'Bhaktinagar',code:'01',status:'active',version:3,up_stops:5,down_stops:5,distance_m:12000,down_auto:true}]:(responses[path]??[]);
      return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(payload)});
    });
    await page.goto(base,{waitUntil:'networkidle'});
    await openPage(page,'Routes & stops');
    const table=page.getByRole('region',{name:'Data table; scroll horizontally to see more columns'}).first();
    await page.getByText('Bhaktinagar').waitFor();
    assert.ok(await table.evaluate(el=>el.scrollWidth>el.clientWidth),'routes table should overflow inside its region');
    await table.hover();
    await page.mouse.wheel(0,500);
    assert.ok(await table.evaluate(el=>el.scrollLeft)>0,'routes table should move with a mouse wheel');
    await table.focus();
    await page.keyboard.press('End');
    assert.ok(await table.evaluate(el=>el.scrollLeft)>0,'routes table should remain keyboard accessible');
    assert.ok((await page.evaluate(()=>document.documentElement.scrollWidth-innerWidth))<=2,'table must not overflow the whole page');
    console.log('PASS routes horizontal mouse and keyboard scroll');
    await context.close();
  });
  parts.push(async()=>{
    const context=await browser.newContext({viewport:sizes[2]});
    const page=await context.newPage();page.setDefaultTimeout(12000);
    await page.route('**/build-info.json*',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({id:'smoke-different-build',action:'rollback'})}));
    await page.goto(`${base}/device-test`,{waitUntil:'networkidle'});
    await page.getByRole('dialog',{name:'GM SmartBus rollback available'}).waitFor();
    console.log('PASS iPhone web rollback prompt');
    await context.close();
  });
let failed=0;
try {
  await Promise.all(Array.from({length:4},async()=>{for(let part;(part=parts.shift());)try{await part()}catch(error){failed++;console.error('FAIL',String(error.stack).split('\n').filter(line=>!line.includes('node_modules')).slice(0,24).join('\n'))}}));
} finally { await browser.close(); }
process.exitCode=failed?1:0;
