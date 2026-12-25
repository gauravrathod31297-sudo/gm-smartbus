# GM SmartBus

Bus fleet management for schools and transport companies: live GPS tracking, routes and timetables, automatic stop announcements in Indian languages, and a separate database for every customer.

Self-hosted with Docker Compose. Licensed under the [GNU AGPL v3](LICENSE).

![Dashboard in the dark look](docs/screenshots/desktop.jpg)

> **Status: pilot.** The server, dashboard and device apps work together and have automated tests. A long trial on moving buses, off-site recovery and an independent security review have not been done yet. All data in the pictures is made up. Map pictures © OpenStreetMap contributors.

## What it does

- **Fleet:** buses, drivers, bus computers and phones, with one-time pairing keys.
- **Routes:** stops placed on a map, up and down directions, timetables, import from CSV.
- **Live tracking:** positions over a WebSocket, 2D and 3D maps, next stop, road distance and ETA from your own OSRM server.
- **Announcements:** next-stop voice messages in English, Hindi, Marathi and Gujarati.
- **Offline first:** bus devices store GPS points when the network drops and upload them later.
- **Companies:** self-service sign-up with approval, licences, seats, and one PostgreSQL database per company.
- **Sign-in:** password plus an e-mailed one-time code, Argon2 password hashes, revocable sessions, roles and permissions checked on the server.
- **Dashboard:** dark and light looks, phone layout, and `Ctrl+K` search for pages and records.

| Phone | Every page |
| --- | --- |
| ![Phone layout](docs/screenshots/phone.jpg) | ![Pages in the dark look](docs/screenshots/pages-dark.jpg) |

## Parts

| Folder | What is in it |
| --- | --- |
| [`backend`](backend) | FastAPI server, background workers, database migrations and tests |
| [`web`](web) | Next.js and TypeScript dashboard for platform and company admins |
| [`android`](android) | Kotlin and Compose app for the phone or tablet on the bus |
| [`android-console`](android-console) | Android admin app |
| [`linux-device`](linux-device) | GPS and announcement agent for a Linux bus computer |
| [`native-admin`](native-admin) | Flutter admin apps for Linux, Windows and iOS |
| [`infra`](infra) | Setup, gateway, backup, restore and the preview stack |

How the parts fit together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Start it

You need Docker with Compose, and Python 3.

```bash
git clone https://github.com/gauravrathod31297-sudo/gm-smartbus.git
cd gm-smartbus
python3 infra/setup.py
docker compose up -d postgres redis
docker compose --profile setup run --build --rm bootstrap
docker compose up -d --build api mail-worker provision-worker operations-worker web gateway
```

Open <http://localhost:3000>. Sign-in codes are sent by e-mail, so fill in the `PLATFORM_SMTP_*` values in `.env` first.

To look around without an e-mail account, use the preview stack. It has its own made-up data and a local mailbox:

```bash
infra/preview/run.sh up
```

### Before you put it on the internet

- Put an HTTPS proxy in front of the gateway, which listens only on `127.0.0.1:3000`. Set `APP_ORIGIN` to your address and `COOKIE_SECURE=true`.
- Never commit `.env`. Keep `ENCRYPTION_KEY` in your backups: saved SMTP passwords cannot be read without it.
- The apps contain the placeholder address `smartbus.example.com`. Change it to your own server before you build them:

```bash
grep -rl smartbus.example.com android-console native-admin linux-device | xargs sed -i 's/smartbus\.example\.com/your.domain/g'
```

## Maps

Street maps come from OpenStreetMap and OpenFreeMap, place search from Photon. Their public servers have fair-use limits, so use your own server or a paid provider for heavy traffic.

Satellite pictures are off by default. [infra/satellite](infra/satellite/README.md) shows how to make a free layer from Copernicus Sentinel-2 pictures. With a licence from another provider, set `NEXT_PUBLIC_SATELLITE_TILE_URL` and `NEXT_PUBLIC_SATELLITE_ATTRIBUTION` to its address and credit, and build the dashboard again. For the bus app, pass `-PSATELLITE_TILE_URL=…` and `-PSATELLITE_ATTRIBUTION=…` to Gradle.

## Tests

```bash
infra/test.sh                          # server, against a throw-away PostgreSQL and Redis
cd web && npm ci && npm run typecheck && node --test tests/*.test.mjs && npm run build
cd android && ./gradlew :app:testDebugUnitTest
cd linux-device && python3 -m unittest discover -s tests
cd native-admin/packages/smartbus_console && flutter test
```

`infra/test.sh` deletes its own test volumes when it finishes. Never point tests at a real database.

## Help and contributing

Questions and faults: open an issue. Changes: see [CONTRIBUTING.md](CONTRIBUTING.md). Security problems: please report them privately as described in [SECURITY.md](SECURITY.md).

## Licence

Copyright (C) 2026 Gaurav Media Private Limited.

GM SmartBus is free software under the GNU Affero General Public License, version 3 only. If you change it and let people use it over a network, you must offer them your source code too. It comes with no warranty. See [LICENSE](LICENSE).

Libraries, fonts, maps and other outside work keep their own licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
