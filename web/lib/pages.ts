// Every page of the console: where it sits, who may see it, and how it is found.
// The server checks each permission again; this only decides what is worth showing.
export type Who = {code: string; permissions: string[]};
export type Page = {name: string; group: string; needs: string[]; hint: string; words?: string; key?: string; platform?: true};

export const GROUPS = [
 {name: 'Overview', tone: 'violet'}, {name: 'Fleet', tone: 'blue'}, {name: 'Routes', tone: 'teal'}, {name: 'People', tone: 'pink'},
 {name: 'Insights', tone: 'amber'}, {name: 'Platform', tone: 'indigo'}, {name: 'Settings', tone: 'slate'},
] as const;

export const PAGES: Page[] = [
 {name: 'Overview', group: 'Overview', needs: ['dashboard.read'], hint: 'What is running and what needs you', words: 'home dashboard', key: 'o'},
 {name: 'Buses', group: 'Fleet', needs: ['fleet.read'], hint: 'Every bus, its route, driver and computer', words: 'vehicle fleet registration', key: 'b'},
 {name: 'Drivers', group: 'Fleet', needs: ['fleet.read'], hint: 'People at the wheel and their licences', words: 'staff licence expiry', key: 'd'},
 {name: 'Devices', group: 'Fleet', needs: ['fleet.read'], hint: 'Bus computers: pairing, connection and GPS', words: 'tracker gps pairing otp phone', key: 'v'},
 {name: 'Complete setup', group: 'Fleet', needs: ['fleet.write', 'routes.write'], hint: 'A new bus with driver, computer and route in one go', words: 'add new quick csv import wizard', key: 'n'},
 {name: 'Live tracking', group: 'Routes', needs: ['tracking.read'], hint: 'Where every bus is now', words: 'map gps position live', key: 'l'},
 {name: 'Routes & stops', group: 'Routes', needs: ['routes.read'], hint: 'Stops in order, both ways, with the timetable', words: 'timetable schedule path csv', key: 'r'},
 {name: 'Announcements', group: 'Routes', needs: ['announcements.read'], hint: 'Languages and order of the spoken stops', words: 'audio voice language hindi marathi gujarati', key: 'a'},
 {name: 'Users', group: 'People', needs: ['users.read'], hint: 'Who can sign in to this workspace', words: 'team invite member password', key: 'u'},
 {name: 'Roles', group: 'People', needs: ['roles.read'], hint: 'What each kind of user may do', words: 'permission access'},
 {name: 'Sessions', group: 'People', needs: [], hint: 'Where your own account is signed in', words: 'security sign out browser'},
 {name: 'Reports', group: 'Insights', needs: ['reports.read'], hint: 'GPS, trips, devices and announcements, with export', words: 'history csv export analytics', key: 'e'},
 {name: 'Audit logs', group: 'Insights', needs: ['audit.read'], hint: 'Who changed what, and when', words: 'history security log'},
 {name: 'Applications', group: 'Platform', needs: ['clients.read'], hint: 'Companies that ask for a workspace', words: 'signup request approve', platform: true, key: 'p'},
 {name: 'Clients', group: 'Platform', needs: ['clients.read'], hint: 'Company workspaces and their licences', words: 'company tenant customer', platform: true, key: 'c'},
 {name: 'Email delivery', group: 'Platform', needs: ['settings.write'], hint: 'What the platform sent, and what failed', words: 'mail outbox queue', platform: true},
 {name: 'Branding', group: 'Settings', needs: ['settings.write'], hint: 'Name, colour and support address', words: 'logo colour theme'},
 {name: 'SMTP', group: 'Settings', needs: ['settings.write'], hint: 'The mail server your e-mails go through', words: 'email mail server'},
 {name: 'Notifications', group: 'Settings', needs: [], hint: 'Which e-mails you want', words: 'alerts email trip device'},
 {name: 'Licence', group: 'Settings', needs: ['licences.read'], hint: 'Plan, seats and end date', words: 'plan renewal seats'},
 {name: 'Downloads', group: 'Settings', needs: ['fleet.read'], hint: 'Apps for buses and administrators', words: 'apk android linux ubuntu windows iphone install release'},
];

export const visiblePages = (who: Who) => PAGES.filter((p) => (!p.platform || who.code === 'platform') && p.needs.every((need) => who.permissions.includes(need)));

export function groupsFor(who: Who) {
 const pages = visiblePages(who);
 const order = who.code === 'platform' ? ['Overview', 'Platform'] : []; // the platform's own work comes first
 return [...GROUPS].sort((a, b) => Number(order.includes(b.name)) - Number(order.includes(a.name)))
  .map((group) => ({...group, pages: pages.filter((p) => p.group === group.name)})).filter((group) => group.pages.length);
}

export const hashOf = (name: string) => '#' + name.toLowerCase().replace(/[^a-z]+/g, '-');

export function pageFromHash(hash: string, who: Who) {
 const pages = visiblePages(who);
 return (pages.find((p) => hashOf(p.name) === hash.split('?')[0]) ?? pages[0]).name;
}

export function findPages(text: string, who: Who) {
 const wanted = text.toLowerCase().trim().split(/\s+/);
 const score = (p: Page) => {
  const name = p.name.toLowerCase(), rest = `${p.group} ${p.hint} ${p.words ?? ''}`.toLowerCase();
  if (!wanted.every((word) => name.includes(word) || rest.includes(word))) return 0;
  return name.startsWith(wanted[0]) ? 3 : wanted.some((word) => name.includes(word)) ? 2 : 1;
 };
 return visiblePages(who).map((p) => ({p, s: score(p)})).filter((x) => x.s).sort((a, b) => b.s - a.s).map((x) => x.p);
}
