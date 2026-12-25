# Third-party work

GM SmartBus uses the work below. Each part keeps its own licence. Libraries are downloaded when you build; they are not stored in this repository.

## Stored in this repository

| Work | Where | Licence |
| --- | --- | --- |
| Studio Admin by Mohammed Arham Khan | parts of `web/components/ui` | MIT, [text](web/vendor/studio-admin/LICENSE) |
| shadcn/ui components | `web/components/ui` | MIT |
| Gradle Wrapper | `android/gradle`, `android-console/gradle` | Apache-2.0 |
| Flutter project templates | `native-admin/apps` | BSD-3-Clause |

The bus icons, route drawings and guides were made for this project.

## Downloaded when you build

| Part | Main libraries | Licences |
| --- | --- | --- |
| Server | FastAPI, Uvicorn, Pydantic, Redis client, RQ, websockets, cryptography, indic-transliteration | MIT, BSD, Apache-2.0 |
| Server | Psycopg | LGPL-3.0 |
| Dashboard | Next.js, React, Radix UI, Tailwind CSS, Leaflet, MapLibre GL, Lucide | MIT, BSD, Apache-2.0, ISC |
| Dashboard | Geist font | SIL Open Font License 1.1 |
| Dashboard | libvips (used by sharp) | LGPL-3.0 |
| Android apps | AndroidX, Jetpack Compose, Kotlin coroutines, MapLibre | Apache-2.0, BSD |
| Flutter apps | Flutter, flutter_map, geolocator, share_plus and others | BSD, MIT, Apache-2.0, MPL-2.0 |

The full lists with versions are in `backend/requirements.lock`, `web/package-lock.json` and the `pubspec.lock` files.

## Run as separate programs

PostgreSQL and PostGIS, Redis 7.4 (RSALv2 or SSPLv1), nginx, OSRM, and optionally cloudflared. Read the Redis licence before you offer Redis itself as a service. Valkey is an open-source replacement.

## Data and online services

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), Open Database License. Keep this credit visible on the maps.
- Street maps from the OpenStreetMap tile server and OpenFreeMap, place search from Photon. Each has its own usage rules.
- No satellite pictures are included. `infra/satellite` can fetch Copernicus Sentinel-2 pictures; they are free to use if the map shows "Contains modified Copernicus Sentinel data" and the year. Other providers need your own licence.
- Voice messages can be made with AI4Bharat Indic Parler-TTS. The model is not included; accept its terms on Hugging Face before you download it. No recorded voices are included.

Google, Android, Windows, Ubuntu, iPhone and other names belong to their owners. This project is not connected with them.
