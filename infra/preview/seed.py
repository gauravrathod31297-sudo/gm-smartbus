#!/usr/bin/env python3
"""Fills the preview stack with made-up records, through the same API the apps use.

  seed.py         make two companies, buses, routes and trips (once)
  seed.py drive   move the running test buses until Ctrl+C, so the live map has something to show
  seed.py codes   print the newest sign-in code for each test address

Only talks to 127.0.0.1:3192. Everything here is test data; nothing is a real person, bus or position.
"""
import http.cookiejar, json, os, re, sys, time, urllib.error, urllib.request, uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API, ORIGIN = 'http://127.0.0.1:3192', 'http://localhost:3191'
HOME = Path(os.environ.get('PREVIEW_HOME', Path.home() / '.local/share/gm-smartbus-preview'))
PASSWORD = dict(line.split('=', 1) for line in (HOME / 'env').read_text().split())['PREVIEW_PASSWORD']
SUPER, CLIENT = 'super@example.com', 'client@example.com'
TOKENS = HOME / 'devices.json'
now = lambda: datetime.now(timezone.utc)


def mails(to):
    return [m for m in (p.read_text() for p in sorted((HOME / 'mail').glob('*.txt'))) if m.startswith(f'To: {to}\n')]


def code_for(to, digits, before):
    for _ in range(60):
        for text in reversed(mails(to)[before:]):
            if found := re.search(rf'(?<!\d)\d{{{digits}}}(?!\d)', text.split('\n\n', 1)[1]):
                return found[0]
        time.sleep(0.5)
    raise SystemExit(f'No code arrived for {to}')


class Api:
    def __init__(self, token=''):
        self.open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open
        self.head = {'Content-Type': 'application/json', 'Origin': ORIGIN, **({'Authorization': 'Bearer ' + token} if token else {})}

    def __call__(self, method, path, data=None):
        request = urllib.request.Request(API + path, json.dumps(data).encode() if data is not None else None, self.head, method=method)
        try:
            with self.open(request, timeout=20) as reply:
                return json.load(reply)
        except urllib.error.HTTPError as error:
            raise SystemExit(f'{method} {path}: {error.code} {error.read().decode()[:400]}')

    def sign_in(self, email):
        before = len(mails(email))
        step = self('POST', '/auth/login', {'email': email, 'password': PASSWORD})
        self('POST', '/auth/verify', {'workspace': step['workspace'], 'challenge_id': step['challenge_id'], 'token': code_for(email, 6, before)})
        self.head['X-CSRF-Token'] = self('GET', '/auth/me')['csrf']
        return self


def first_password(email):
    before = len(mails(email))
    step = Api()('POST', '/auth/challenge', {'email': email, 'purpose': 'reset'})
    Api()('POST', '/auth/verify', {'workspace': step['workspace'], 'challenge_id': step['challenge_id'], 'token': code_for(email, 8, before), 'password': PASSWORD})


# name, code, bus, registration, seats, driver, stops (public places in Ahmedabad)
ROUTES = [
    ('Riverfront line', 'RF-01', 'Sabarmati Express', 'GJ-01-AB-1201', 42, 'Test Driver One', [
        ('Sabarmati Ashram', 'साबरमती आश्रम', 'साबरमती आश्रम', 'સાબરમતી આશ્રમ', 23.0608, 72.5809), ('RTO Circle', 'आरटीओ सर्कल', 'आरटीओ सर्कल', 'આરટીઓ સર્કલ', 23.0680, 72.5790),
        ('Usmanpura', 'उस्मानपुरा', 'उस्मानपुरा', 'ઉસ્માનપુરા', 23.0470, 72.5700), ('Income Tax', 'इनकम टैक्स', 'इन्कम टॅक्स', 'ઇન્કમ ટેક્સ', 23.0415, 72.5710),
        ('Town Hall', 'टाउन हॉल', 'टाउन हॉल', 'ટાઉન હોલ', 23.0230, 72.5715), ('Paldi', 'पालडी', 'पालडी', 'પાલડી', 23.0120, 72.5620)]),
    ('University loop', 'UN-02', 'Campus Shuttle', 'GJ-01-AB-1202', 32, 'Test Driver Two', [
        ('Gujarat University', 'गुजरात विश्वविद्यालय', 'गुजरात विद्यापीठ', 'ગુજરાત યુનિવર્સિટી', 23.0365, 72.5460), ('Vijay Cross Roads', 'विजय चार रास्ता', 'विजय चौक', 'વિજય ચાર રસ્તા', 23.0430, 72.5490),
        ('Commerce Six Roads', 'कॉमर्स छह रास्ता', 'कॉमर्स सहा रस्ता', 'કોમર્સ છ રસ્તા', 23.0385, 72.5550), ('Law Garden', 'लॉ गार्डन', 'लॉ गार्डन', 'લો ગાર્ડન', 23.0265, 72.5610)]),
    ('Airport link', 'AP-03', 'Sky Connector', 'GJ-01-AB-1203', 28, 'Test Driver Three', [
        ('Airport', 'हवाई अड्डा', 'विमानतळ', 'એરપોર્ટ', 23.0734, 72.6266), ('Hansol', 'हंसोल', 'हंसोल', 'હાંસોલ', 23.0800, 72.6180),
        ('Shahibaug', 'शाहीबाग', 'शाहीबाग', 'શાહીબાગ', 23.0560, 72.5940), ('Kalupur Station', 'कालूपुर स्टेशन', 'कालुपूर स्टेशन', 'કાલુપુર સ્ટેશન', 23.0270, 72.6010)]),
    ('Lake circular', 'LK-04', 'Kankaria Rider', 'GJ-01-AB-1204', 36, 'Test Driver Four', [
        ('Kankaria Lake', 'कांकरिया झील', 'कांकरिया तलाव', 'કાંકરિયા તળાવ', 23.0063, 72.6011), ('Maninagar', 'मणिनगर', 'मणिनगर', 'મણિનગર', 22.9970, 72.6030),
        ('Geeta Mandir', 'गीता मंदिर', 'गीता मंदिर', 'ગીતા મંદિર', 23.0130, 72.5920)]),
]


def point(stops, share):
    """A place on the straight lines between the stops, share 0..1 of the way."""
    at = min(share, 0.9999) * (len(stops) - 1)
    a, b, f = stops[int(at)], stops[int(at) + 1], at % 1
    return a[4] + (b[4] - a[4]) * f, a[5] + (b[5] - a[5]) * f


def fix(sequence, when, place, trip=None, speed=8.0):
    return {'id': str(uuid.uuid4()), 'trip_id': trip, 'sequence': sequence, 'recorded_at': when.isoformat(),
            'latitude': place[0], 'longitude': place[1], 'accuracy_m': 8, 'speed_mps': speed}


def seed():
    if TOKENS.exists():
        raise SystemExit('The test data is already there.')
    boss = Api().sign_in(SUPER)
    boss('POST', '/clients', {'code': 'riverline', 'name': 'Riverline Transport', 'admin_email': CLIENT})
    boss('POST', '/clients', {'code': 'hilltop', 'name': 'Hilltop School Buses', 'admin_email': 'hilltop@example.com'})
    for _ in range(60):
        if {c['status'] for c in boss('GET', '/clients')} == {'active'}:
            break
        time.sleep(1)
    else:
        raise SystemExit('The companies were not provisioned in a minute.')
    for company, person in (('Coastal Travels', 'Asha Test'), ('Metro Staff Transport', 'Ravi Test')):
        Api()('POST', '/signup', {'company_name': company, 'contact_name': person, 'contact_email': person.split()[0].lower() + '@example.com',
                                  'contact_phone': '+91 00000 00000', 'notes': 'Test request: 12 buses, two shifts.'})
    first_password(CLIENT)
    client = Api().sign_in(CLIENT)
    client('PUT', '/settings/smtp', {'host': 'mailbox', 'port': 2525, 'username': '', 'password': 'unused', 'sender': 'riverline@example.com', 'tls': False})
    client('PUT', '/settings/branding', {'display_name': 'Riverline Transport', 'accent_color': '#7c5cff', 'support_email': 'support@example.com'})
    devices = []
    for n, (name, code, bus, plate, seats, driver, stops) in enumerate(ROUTES):
        made = client('POST', '/quick-setup', {
            'bus': {'name': bus, 'registration': plate, 'capacity': seats}, 'route': {'name': name, 'code': code},
            'driver': {'name': driver, 'phone': f'+91 00000 0000{n}', 'licence_number': f'TEST-DL-{n + 1:04}', 'licence_expires_on': str(date.today() + timedelta(days=[400, 20, 700, 90][n]))},
            'device': {'name': f'Bus computer {n + 1}', 'platform': 'android' if n != 2 else 'linux'},
            'stops': [dict(zip(('name', 'name_hi', 'name_mr', 'name_gu', 'latitude', 'longitude'), s)) for s in stops]})
        client('POST', f"/routes/{made['route_id']}/services/bulk", {'services': [
            {'direction': d, 'departure_from': t, 'arrival_by': a, 'days': [0, 1, 2, 3, 4, 5], 'label': label}
            for d, t, a, label in (('up', '07:30', '08:20', 'Morning'), ('down', '17:45', '18:40', 'Evening'))]})
        if n == 3:
            continue  # this one stays without a paired computer
        token = Api()('POST', '/device/activate', {'workspace': 'riverline', 'device_id': made['device_id'], 'activation_code': made['activation_code'],
                                                   'platform': 'android' if n != 2 else 'linux'})['access_token']
        box = Api(token)
        route = box('GET', '/device/routes')[0]
        box('POST', '/device/heartbeat', {'battery_percent': 90 - n * 23, 'gps_enabled': True, 'app_version': '2.1.5'})
        sequence, trip = 0, None
        for ago in range(6, 0, -1):  # finished trips on the last days
            trip, start = str(uuid.uuid4()), now() - timedelta(days=ago, hours=n)
            body = {'id': trip, 'route_id': route['id'], 'route_version_id': route['version_id'], 'direction': 'up' if ago % 2 else 'down', 'started_at': start.isoformat()}
            box('PUT', f'/device/trips/{trip}', body)
            way = stops if ago % 2 else stops[::-1]
            box('POST', '/device/locations', {'events': [fix(sequence + i + 1, start + timedelta(minutes=i * 2), point(way, i / 20), trip) for i in range(20)]})
            sequence += 20
            for i, stop in enumerate(made['stop_ids']):
                box('PUT', f'/device/announcements/{uuid.uuid4()}', {'trip_id': trip, 'stop_id': stop, 'status': 'failed' if ago == 3 and i == 1 else 'played', 'languages': ['en', 'hi', 'mr', 'gu'],
                                                                    'eta_seconds': 25, 'occurred_at': (start + timedelta(minutes=5 + i * 6)).isoformat()})
            box('PUT', f'/device/trips/{trip}', {**body, 'ended_at': (start + timedelta(minutes=45)).isoformat()})
        trip = None
        if n < 2:  # two buses are on the road now
            trip = str(uuid.uuid4())
            box('PUT', f'/device/trips/{trip}', {'id': trip, 'route_id': route['id'], 'route_version_id': route['version_id'], 'direction': 'up', 'started_at': (now() - timedelta(minutes=4)).isoformat()})
        devices.append({'token': token, 'sequence': sequence, 'trip': trip, 'stops': stops, 'battery': 90 - n * 23})
    client('POST', '/fleet/buses', {'name': 'Spare Bus', 'registration': 'GJ-01-AB-1290', 'capacity': 40, 'status': 'maintenance'})
    client('POST', '/fleet/drivers', {'name': 'Test Driver Five', 'phone': '', 'licence_number': 'TEST-DL-0005', 'licence_expires_on': str(date.today() + timedelta(days=250))})
    roles = {r['name']: r['id'] for r in client('GET', '/roles/assignable')}
    for person, role in (('Meera Manager', 'Manager'), ('Omkar Operator', 'Operator'), ('Vidya Viewer', 'Viewer')):
        client('POST', '/invitations', {'email': person.split()[0].lower() + '@example.com', 'name': person, 'role_id': roles[role]})
    TOKENS.write_text(json.dumps(devices))
    print(f'Ready. Sign in as {SUPER} or {CLIENT}; the password is PREVIEW_PASSWORD in {HOME}/env, codes: seed.py codes')


def drive():
    devices, start = json.loads(TOKENS.read_text()), time.time()
    while True:
        try:
            for n, d in enumerate(devices):
                box = Api(d['token'])
                box('POST', '/device/heartbeat', {'battery_percent': d['battery'], 'gps_enabled': True, 'app_version': '2.1.5'})
                if d['trip']:
                    share = (time.time() - start) / 600 + 0.15 * (n + 1)
                    share = 1 - abs(share % 2 - 1)  # there and back
                    d['sequence'] += 1
                    box('POST', '/device/locations', {'events': [fix(d['sequence'], now(), point(d['stops'], share), d['trip'])]})
        except OSError as problem:  # the API is being restarted
            print(problem, flush=True)
        TOKENS.write_text(json.dumps(devices))
        time.sleep(5)


def codes():
    for who in (SUPER, CLIENT):
        found = [re.search(r'(?<!\d)(\d{8}|\d{6})(?!\d)', m.split('\n\n', 1)[1]) for m in mails(who)]
        print(who, next((f[0] for f in reversed(found) if f), 'no code yet'))


{'drive': drive, 'codes': codes}.get(sys.argv[1] if len(sys.argv) > 1 else '', seed)()
