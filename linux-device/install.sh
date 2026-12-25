#!/usr/bin/env bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
  echo 'Run this installer as root on the intended Ubuntu/Debian bus device.' >&2
  exit 1
fi
if ! command -v apt-get >/dev/null; then
  echo 'This installer currently supports Ubuntu/Debian with apt-get.' >&2
  exit 1
fi

bundle_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
wheel=$(find "$bundle_dir" -maxdepth 1 -name 'gm_smartbus_linux_device-*.whl' -print -quit)
if [[ -z "$wheel" ]]; then
  echo 'The Linux device wheel is missing from this archive.' >&2
  exit 1
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y python3-venv gpsd espeak-ng alsa-utils
if ! id gmsmartbus >/dev/null 2>&1; then
  useradd --system --home-dir /var/lib/gm-smartbus --shell /usr/sbin/nologin gmsmartbus
fi
install -d -m 750 -o gmsmartbus -g gmsmartbus /var/lib/gm-smartbus
install -d -m 755 /opt/gm-smartbus-device
python3 -m venv /opt/gm-smartbus-device/venv
/opt/gm-smartbus-device/venv/bin/pip install --no-index "$wheel"
install -m 644 "$bundle_dir/gm-smartbus-device.service" /etc/systemd/system/gm-smartbus-device.service
systemctl daemon-reload
cat > /usr/local/bin/gm-smartbus-pair <<'PAIR_SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
if [[ ${EUID} -ne 0 ]]; then echo 'Run: sudo gm-smartbus-pair' >&2; exit 1; fi
runuser -u gmsmartbus -- /opt/gm-smartbus-device/venv/bin/python -m gm_smartbus_linux pair --config /var/lib/gm-smartbus/device.json
systemctl enable --now gm-smartbus-device
systemctl restart gm-smartbus-device
echo 'GM SmartBus is paired. The tracking service will start automatically after reboot.'
PAIR_SCRIPT
chmod 755 /usr/local/bin/gm-smartbus-pair
cat > /usr/local/bin/gm-smartbus-start <<'START_SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
if [[ ${EUID} -ne 0 ]]; then echo 'Run: sudo gm-smartbus-start' >&2; exit 1; fi
runuser -u gmsmartbus -- /opt/gm-smartbus-device/venv/bin/python -m gm_smartbus_linux start-trip --config /var/lib/gm-smartbus/device.json
systemctl restart gm-smartbus-device
START_SCRIPT
chmod 755 /usr/local/bin/gm-smartbus-start
cat > /usr/local/bin/gm-smartbus-languages <<'LANGUAGE_SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
if [[ ${EUID} -ne 0 ]]; then echo 'Run: sudo gm-smartbus-languages' >&2; exit 1; fi
runuser -u gmsmartbus -- /opt/gm-smartbus-device/venv/bin/python -m gm_smartbus_linux languages --config /var/lib/gm-smartbus/device.json "$@"
LANGUAGE_SCRIPT
chmod 755 /usr/local/bin/gm-smartbus-languages
cat > /usr/local/bin/gm-smartbus-test-announcement <<'TEST_SCRIPT'
#!/usr/bin/env bash
set -euo pipefail
if [[ ${EUID} -ne 0 ]]; then echo 'Run: sudo gm-smartbus-test-announcement' >&2; exit 1; fi
runuser -u gmsmartbus -- /opt/gm-smartbus-device/venv/bin/python -m gm_smartbus_linux test-announcement --config /var/lib/gm-smartbus/device.json
TEST_SCRIPT
chmod 755 /usr/local/bin/gm-smartbus-test-announcement
if [[ -t 0 ]]; then
  echo 'Announcement languages: en=English hi=Hindi mr=Marathi gu=Gujarati.'
  read -r -p 'Choose language codes separated by spaces [en hi mr gu]: ' language_choice
  if [[ -n "$language_choice" ]]; then
    read -r -a language_codes <<< "$language_choice"
    /usr/local/bin/gm-smartbus-languages --select "${language_codes[@]}"
  fi
fi
if [[ -f /var/lib/gm-smartbus/device.json ]]; then
  systemctl enable --now gm-smartbus-device
  systemctl restart gm-smartbus-device
  echo 'Existing paired device updated; its saved token and trip progress were preserved.'
fi
echo 'Installed GM SmartBus Linux device agent.'
echo 'Next: issue a one-time pairing key in the client Devices page, then run:'
echo 'sudo gm-smartbus-pair'
echo 'Paste the key at the hidden prompt. Pairing starts the service automatically.'
echo 'At every boot, GPS detects the assigned bus route and direction; trips start and end automatically.'
echo 'Change announcement languages locally: sudo gm-smartbus-languages --select en hi mr gu'
echo 'Test the speaker: sudo gm-smartbus-test-announcement'
