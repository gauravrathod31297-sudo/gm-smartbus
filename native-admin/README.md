# Flutter admin apps

Two separate native apps that share `packages/smartbus_console`:

- `apps/client_admin`: company admin
- `apps/super_admin`: platform admin

Change `smartbus.example.com` to your server first (see the main README). Use Flutter 3.47.5 or a compatible version.

**Ubuntu** (needs clang, cmake, ninja, GTK and `libsecret-1-dev`):

```bash
cd apps/client_admin
flutter build linux --release
cd ../..
installers/linux/build-deb.sh client_admin
```

**Windows** (needs Visual Studio 2022 with C++ and NSIS 3): run `installers\windows\build-all.ps1`. The installers are not code-signed.

**iOS** (needs a Mac, Xcode and your own Apple signing): `flutter build ios --release`.

Tests:

```bash
cd packages/smartbus_console
flutter analyze
flutter test
```
