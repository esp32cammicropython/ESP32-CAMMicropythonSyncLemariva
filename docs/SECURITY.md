# Security Notes

Read this before putting the device on any network you care about.

## What is open by design

- **No authentication anywhere.** The web UI, the REST API, snapshot and
  stream endpoints, file upload and the reboot endpoint are reachable by
  anyone who can reach the device's IP.
- `GET /api/config` returns the configuration with passwords **blanked**
  by default. Setting `httpd.expose_secrets: true` returns them verbatim —
  do not enable this on a shared network. (In the previous release the
  WiFi and MQTT passwords were returned to every browser.)
- The Settings page no longer receives or prefills the WiFi password; an
  empty password field keeps the stored one.
- Deleting gallery files is POST-only now, but still unauthenticated.
- The Setup Wizard AP (`ESP32-CAM-Setup`) is open when
  `wifi.ap.password` is empty. Set a WPA2 password in `config.json` if the
  AP is ever enabled.

## What this means in practice

- **Home LAN:** acceptable for a hobby camera. Any LAN user can reboot the
  device and read its config (without passwords).
- **Internet:** **do not port-forward.** If you must reach it remotely,
  put it behind a VPN or an authenticating reverse proxy you control.
- **Shared / office / hotel networks:** treat the device as public.

## MQTT and webhooks

- MQTT credentials from `config.json` are now actually sent in the
  CONNECT packet (previously they were read but never transmitted). Use
  broker auth — and remember that a public broker exposes your images to
  every subscriber of your topic.
- **TLS (webhook or MQTT with `tls: true`) encrypts traffic but does not
  verify the server certificate.** The device has no CA bundle and the
  suite does not ship one (RAM constraints on the lemariva firmware). A
  man-in-the-middle with network control could present their own
  certificate. If that threat model matters, keep these endpoints inside
  a trusted network segment.

## Uploads

- The OTA upload endpoint writes to the device root (`/`) with a 64 KB
  size cap and rejects path traversal and hidden filenames. It is still
  unauthenticated — anyone on the network can replace `config.json`.
- Prefer Thonny/`mpremote` for Python code (also kinder to flash wear).

## Secrets in the repository

- The shipped `config.json` contains **no secrets**: empty SSID/password,
  empty webhook URL, empty broker.
- If you keep real credentials in a local copy, keep it out of git
  (`config.local.json` is in `.gitignore`).

## Reporting

This is a hobby-grade project. There is no security release process; if
you find a vulnerability, open an issue with reproduction steps that do
not include real credentials or private network details.
