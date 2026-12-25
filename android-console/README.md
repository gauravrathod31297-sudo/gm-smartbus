# Android admin apps

Two native Jetpack Compose apps from one project, without a web view:

| Flavor | Package | For |
| --- | --- | --- |
| `platform` | `com.gmsmartbus.superadmin` | Platform admin |
| `client` | `com.gmsmartbus.clientadmin` | Company admin |

They do not have every feature of the web dashboard yet.

Change `smartbus.example.com` to your server first (see the main README), then build with JDK 25 and Android SDK 36:

```bash
./gradlew :app:assemblePlatformDebug :app:assembleClientDebug
```

Satellite maps are optional and need your own licensed tile address: `-PSATELLITE_TILE_URL=…` and `-PSATELLITE_ATTRIBUTION=…`. Without them the button is hidden.

For signed releases set `SMARTBUS_KEYSTORE_PATH`, `SMARTBUS_KEYSTORE_PASSWORD` and `SMARTBUS_KEY_PASSWORD`. Never commit them.
