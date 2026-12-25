// Real pages of the preview stack (infra/preview), both roles, computer and phone.
//   node tests/preview-tour.mjs OUTPUT_FOLDER [page name ...]
import {execFileSync} from 'node:child_process';
import {existsSync, mkdirSync, readFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {chromium} from 'playwright-core';

const [out, ...only] = process.argv.slice(2);
const base = 'http://localhost:3191', home = process.env.PREVIEW_HOME || homedir() + '/.local/share/gm-smartbus-preview';
const password = readFileSync(home + '/env', 'utf8').match(/PREVIEW_PASSWORD=(.*)/)[1];
const seed = new URL('../../infra/preview/seed.py', import.meta.url).pathname;
const code = (email) => execFileSync('python3', [seed, 'codes']).toString().split('\n').find((l) => l.startsWith(email)).split(' ')[1];
const CLIENT = ['Overview', 'Complete setup', 'Buses', 'Drivers', 'Devices', 'Routes & stops', 'Live tracking', 'Announcements', 'Users', 'Roles', 'Sessions', 'Reports', 'Audit logs', 'Branding', 'SMTP', 'Notifications', 'Licence', 'Downloads'];
const roles = {client: CLIENT, super: [...CLIENT, 'Applications', 'Clients', 'Email delivery']};
const sizes = {desktop: {width: 1440, height: 900}, phone: {width: 390, height: 844}};
mkdirSync(out, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome', args: ['--no-sandbox', '--enable-unsafe-swiftshader']});
const problems = [];

async function signIn(role) {
  const file = `${home}/session-${role}.json`, email = role + '@example.com';
  if (existsSync(file)) {
    const old = await browser.newContext({storageState: file});
    if ((await old.request.get(base + '/api/auth/me')).ok()) { await old.close(); return file; }
    await old.close();
  }
  const context = await browser.newContext();
  const post = (path, data) => context.request.post(base + '/api' + path, {data, headers: {Origin: base}});
  const before = code(email), step = await (await post('/auth/login', {email, password})).json();
  let now = before;
  for (let i = 0; now === before && i < 40; i++) { await new Promise((r) => setTimeout(r, 400)); now = code(email); }
  const done = await post('/auth/verify', {workspace: step.workspace, challenge_id: step.challenge_id, token: now});
  if (!done.ok()) throw new Error('Sign-in failed: ' + await done.text());
  await context.storageState({path: file});
  await context.close();
  return file;
}

async function tour(role, size, storageState) {
  const context = await browser.newContext({viewport: sizes[size], storageState, reducedMotion: 'reduce', colorScheme: process.env.LOOK === 'light' ? 'light' : 'dark'});
  if (process.env.LOOK) await context.addInitScript((look) => localStorage.setItem('gm-smartbus-look', look), process.env.LOOK);
  const page = await context.newPage();
  let at = '';
  page.on('console', (m) => m.type() === 'error' && problems.push(`${role}/${size}/${at}: ${m.text().slice(0, 200)}`));
  page.on('pageerror', (e) => problems.push(`${role}/${size}/${at}: ${e.message.slice(0, 200)}`));
  await page.goto(base);
  for (const name of roles[role].filter((n) => !only.length || only.includes(n))) {
    at = name;
    if (process.env.OLD) {
      if (size === 'phone') await page.getByLabel('Toggle navigation').first().click();
      const find = page.getByLabel('Search all pages');
      await find.fill(name);
      await page.locator('[data-sidebar=content]').getByRole('button', {name, exact: true}).last().click();
      if (size === 'phone') await page.keyboard.press('Escape');
    } else await page.goto(`${base}/#${name.toLowerCase().replace(/[^a-z]+/g, '-')}`);
    await page.waitForLoadState('networkidle', {timeout: 6000}).catch(() => {});
    await page.waitForTimeout(500);
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (wide > 1) problems.push(`${role}/${size}/${name}: the page is ${wide}px too wide`);
    await page.screenshot({path: `${out}/${role}-${size}-${name.toLowerCase().replace(/[^a-z]+/g, '-')}.png`});
  }
  await context.close();
}
const files = {client: await signIn('client'), super: await signIn('super')};
await Promise.all(Object.keys(sizes).flatMap((size) => Object.keys(roles).map((role) => tour(role, size, files[role]).catch((e) => problems.push(`${role}/${size}: STOPPED ${e.message.slice(0, 300)}`)))));
await browser.close();
console.log([...new Set(problems)].join('\n') || 'No problems');
