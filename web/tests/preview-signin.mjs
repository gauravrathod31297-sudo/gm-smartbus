// Real sign-in on the preview stack: password, code from the test mailbox, live socket, reset, sign out.
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {homedir} from 'node:os';
import {chromium} from 'playwright-core';

const base = 'http://localhost:3191', home = process.env.PREVIEW_HOME || homedir() + '/.local/share/gm-smartbus-preview', email = 'client@example.com';
const password = readFileSync(home + '/env', 'utf8').match(/PREVIEW_PASSWORD=(.*)/)[1];
const seed = new URL('../../infra/preview/seed.py', import.meta.url).pathname;
const code = () => execFileSync('python3', [seed, 'codes']).toString().split('\n').find((l) => l.startsWith(email))?.split(' ')[1];
async function newCode(before) { for (let i = 0; i < 60; i++) { const now = code(); if (now !== before) return now; await new Promise((r) => setTimeout(r, 400)); } throw new Error('No new code in the test mailbox'); }

const browser = await chromium.launch({executablePath: process.env.CHROME_BIN || '/usr/bin/google-chrome', args: ['--no-sandbox']});
try {
  const page = await browser.newPage({viewport: {width: 1440, height: 900}});
  page.setDefaultTimeout(12000);
  // Development mode opens a first socket and closes it at once, so any socket counts; `seed.py drive` moves the buses.
  const live = new Promise((done) => page.on('websocket', (ws) => ws.on('framereceived', ({payload}) => String(payload).includes('"type":"location"') && done())));
  async function signIn() {
    const before = code();
    await page.getByLabel('Email address').fill(email);
    await page.getByLabel('Password', {exact: true}).fill(password);
    await page.getByRole('button', {name: 'Send login code'}).click();
    const box = page.getByLabel('6-digit login code');
    await box.waitFor();
    return {box, now: await newCode(before)};
  }
  await page.goto(base + '/#live-tracking');
  const {box, now} = await signIn();
  await box.pressSequentially(now === '000000' ? '111111' : '000000');
  await page.getByRole('alert').filter({hasText: /code/i}).waitFor();
  assert.equal(await box.inputValue(), '');
  await box.pressSequentially(now);
  await page.getByRole('heading', {level: 1, name: 'Live tracking'}).waitFor();
  console.log('PASS a wrong code is refused, the right one opens the page that was asked for');
  await Promise.race([live, new Promise((_, no) => setTimeout(() => no(new Error('No live position in 25 s')), 25000))]);
  console.log('PASS live positions arrive over the socket');
  await page.getByRole('button', {name: 'Your account'}).click();
  await page.getByRole('menuitem', {name: 'Sign out'}).click();
  await page.getByRole('heading', {name: 'Welcome back'}).waitFor();
  assert.equal((await page.request.get(base + '/api/auth/me')).status(), 401);
  console.log('PASS signing out ends the session on the server');
  await page.getByRole('button', {name: 'Forgot the password?'}).click();
  const before = code();
  await page.getByLabel('Email address').fill(email);
  await page.getByRole('button', {name: 'Send reset email'}).click();
  await page.getByLabel('8-digit reset code').fill(await newCode(before));
  await page.getByLabel('New password (14+ characters)').fill(password);
  await page.getByLabel('Repeat new password').fill(password);
  await page.getByRole('button', {name: 'Save new password'}).click();
  await page.getByText('Password reset. Sign in with your new password').waitFor();
  const again = await signIn();
  await again.box.pressSequentially(again.now);
  await page.getByRole('heading', {level: 1, name: 'Live tracking'}).waitFor();
  console.log('PASS reset by e-mail, then signing in again');
} finally { await browser.close(); }
