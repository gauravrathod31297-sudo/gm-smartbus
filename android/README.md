# Bus app for Android

A Kotlin and Jetpack Compose app for the phone or tablet on the bus. It pairs once with the server, keeps the route offline, records GPS during a trip and speaks before each stop. Points that could not be sent are saved and sent later.

Build it with JDK 17 and Android SDK 36. Give it the address of your own server:

```bash
./gradlew :app:assembleDebug -PAPI_BASE_URL=https://your.domain/api/
./gradlew :app:testDebugUnitTest
```

Satellite maps are optional and need your own licensed tile address: `-PSATELLITE_TILE_URL='https://…/{z}/{x}/{y}'` and `-PSATELLITE_ATTRIBUTION='© …'`. Without them the button is hidden.

For a signed release set `SMARTBUS_KEYSTORE_PATH`, `SMARTBUS_KEYSTORE_PASSWORD` and `SMARTBUS_KEY_PASSWORD`. Keep the key safe and out of Git: later versions must be signed with the same key.

Before you use it with passengers, test on the real phone with the screen locked, with the network lost and restored, and on the real road. A network position can be less exact than GPS; arrival at a stop needs a position within 40 metres.
