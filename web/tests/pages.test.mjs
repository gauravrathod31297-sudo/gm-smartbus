import test from 'node:test';
import assert from 'node:assert/strict';
import {GROUPS, PAGES, findPages, groupsFor, hashOf, pageFromHash, visiblePages} from '../lib/pages.ts';
import {attention} from '../lib/attention.ts';
import {ago, dayWord} from '../lib/when.ts';
import {scaleTop} from '../lib/scale.ts';

const everything = [...new Set(PAGES.flatMap((p) => p.needs))];
const company = {code: 'example', permissions: everything}, platform = {code: 'platform', permissions: everything};
const names = (profile) => visiblePages(profile).map((p) => p.name);

test('platform pages never appear in a company, whatever its permissions say', () => {
  for (const name of ['Applications', 'Clients', 'Email delivery']) {
    assert.ok(!names(company).includes(name));
    assert.ok(names(platform).includes(name));
  }
});
test('a page needs every permission it lists', () => {
  assert.ok(!names({code: 'example', permissions: ['fleet.write']}).includes('Complete setup'));
  assert.ok(names({code: 'example', permissions: ['fleet.write', 'routes.write']}).includes('Complete setup'));
});
test('every page is in exactly one group and groups without pages are left out', () => {
  const listed = GROUPS.map((g) => g.name);
  assert.ok(PAGES.every((p) => listed.includes(p.group)));
  assert.deepEqual(groupsFor({code: 'example', permissions: []}).map((g) => g.name), ['People', 'Settings']);
});
test('each page has its own address and comes back from it', () => {
  assert.equal(new Set(PAGES.map((p) => hashOf(p.name))).size, PAGES.length);
  for (const p of PAGES) assert.equal(pageFromHash(hashOf(p.name), platform), p.name);
});
test('an unknown or forbidden address opens the first page the person may see', () => {
  assert.equal(pageFromHash('#clients', company), 'Overview');
  assert.equal(pageFromHash('#nothing', company), 'Overview');
  assert.equal(pageFromHash('#buses', {code: 'example', permissions: ['reports.read']}), 'Sessions');
});
test('finding pages: names first, then what they are for', () => {
  assert.equal(findPages('bus', company)[0].name, 'Buses');
  assert.equal(findPages('mail server', company)[0].name, 'SMTP');
  assert.deepEqual(findPages('clients', company), []);
});

test('the overview lists only real problems, the serious ones first', () => {
  assert.deepEqual(attention({}), []);
  const list = attention({
    buses: {needs_setup: 2}, drivers: {expired: 1, expiring_soon: 0}, devices: {assigned: 4, online: 3, awaiting_activation: 0}, licence: {days_remaining: 9}, trips_running: 1,
  });
  assert.deepEqual(list.map((x) => [x.level, x.text, x.page]), [
    ['bad', '1 driver licence has expired', 'Drivers'],
    ['warn', '2 active buses need setup', 'Buses'],
    ['warn', 'Company licence ends in 9 days', 'Licence'],
  ]);
  assert.equal(attention({devices: {assigned: 4, online: 0}, trips_running: 2})[0].text, 'No bus computer is online while 2 trips are running');
});

test('for the platform its own section comes right after the overview', () => {
  assert.deepEqual(groupsFor(platform).slice(0, 2).map((g) => g.name), ['Overview', 'Platform']);
  assert.equal(groupsFor(company)[1].name, 'Fleet');
});
test('the platform sees waiting companies, ending licences and failed mail', () => {
  assert.deepEqual(attention({applications: 2, portfolio: {expired: 1, expiring: 3}, failed_mail: 1}).map((x) => [x.level, x.text, x.page]), [
    ['bad', '1 company licence has expired', 'Clients'],
    ['bad', '1 e-mail could not be sent', 'Email delivery'],
    ['warn', '2 companies wait for your answer', 'Applications'],
    ['warn', '3 company licences end within 30 days', 'Clients'],
  ]);
});
test('days are said in words', () => {
  const now = new Date(2026, 11, 25, 22, 0);
  assert.equal(dayWord(new Date(2026, 11, 25, 23, 50), now), 'Today');
  assert.equal(dayWord(new Date(2026, 11, 26, 0, 5), now), 'Tomorrow');
  assert.equal(dayWord(new Date(2026, 11, 28, 9, 0), now), 'Monday');
  assert.equal(dayWord(new Date(2027, 0, 9, 9, 0), now), '9 Jan 2027');
  assert.equal(ago(new Date(2026, 11, 25, 21, 58), now), '2 minutes ago');
  assert.equal(ago(new Date(2026, 11, 25, 21, 59, 40), now), 'just now');
  assert.equal(ago(new Date(2026, 11, 22, 21, 0), now), '3 days ago');
});
test('the chart scale ends on a clean number that can be halved', () => {
  assert.deepEqual([0, 1, 3, 7, 11, 23, 180].map(scaleTop), [2, 2, 4, 8, 20, 40, 200]);
});
