# Mac Network Scanner

[![CI](https://github.com/JohnWasinger/mac-network-scanner/actions/workflows/ci.yml/badge.svg)](https://github.com/JohnWasinger/mac-network-scanner/actions/workflows/ci.yml)

A small, dependency-free Java tool that lists the devices on your local Wi-Fi/LAN and the Bluetooth devices paired with your Mac. You can use it from the terminal or through a local web UI. An optional Django companion app ([Scan history](#scan-history-django)) records every scan, so you can see when each device joins and leaves the network.

![Web UI screenshot](docs/screenshot.png)

**Live demo (sample data):** enable GitHub Pages for this repo (see below) and the UI is served from `docs/` in demo mode.

## How it works

| Source | What it does | What it finds |
|---|---|---|
| **Wi-Fi / LAN** | Pings every address on the Mac's local subnet (`en*` interface, capped at a /24) in parallel, then reads `arp -a` | Every host that answers ARP, including devices that ignore ping |
| **Bluetooth** | Parses `system_profiler SPBluetoothDataType` | Devices **paired** with this Mac (connected or not) |

The ping sweep matters because the ARP table is only a cache. A device that hasn't talked to your Mac in roughly 20 minutes isn't in it. Pinging first forces an ARP exchange with every host, so the results stay consistent from run to run.

MAC addresses are normalized (macOS's `arp` drops leading zeros). Addresses with the locally-administered bit set are flagged as **private**. Those are the randomized "Private Wi-Fi Address" values that iPhones, Macs and Android phones use. Multicast and broadcast entries are filtered out.

## Requirements

- macOS (uses `arp`, `ping` and `system_profiler`)
- Java 8 or newer (no external libraries)

## Build and run

```sh
./build.sh

# Terminal output
java -cp out NetworkScannerApp

# Web UI at http://localhost:8080
java -cp out NetworkScannerApp --web
# or choose a port
java -cp out NetworkScannerApp --web 9000
```

Example terminal output (sample data):

```
Scanning local wireless and Bluetooth interfaces...

Sweeping 192.168.1.0/24 ...
[Wi-Fi    ] router.home.local                | ID/IP: 192.168.1.1 (a4:91:b1:0c:22:10)
[Wi-Fi    ] office-printer.home.local        | ID/IP: 192.168.1.23 (3c:2a:f4:81:5e:07)
[Wi-Fi    ] Unknown Wi-Fi Device             | ID/IP: 192.168.1.104 (6e:1f:83:d2:7a:4b, private MAC)
[Bluetooth] Magic Keyboard                   | ID/IP: F0:18:98:6B:3C:52

Total devices found: 4
```

## Web UI

`--web` starts the JDK's built-in HTTP server on **localhost only**, so other machines on the network can't trigger scans or read the results.

- `GET /`: the dashboard (`docs/index.html`)
- `GET /api/scan`: runs a scan and returns JSON

```json
{
  "scannedAt": "2026-12-16T17:30:00Z",
  "durationMs": 4210,
  "devices": [
    { "type": "Wi-Fi", "name": "router.home.local", "ip": "192.168.1.1",
      "mac": "a4:91:b1:0c:22:10", "privateMac": false }
  ]
}
```

The dashboard has summary counts, Wi-Fi/Bluetooth filters, search, sortable columns, optional auto-refresh, and a **new** tag on devices that appeared since the previous scan.

### GitHub Pages demo

The page switches to demo mode (invented sample data, clearly labeled) when it's served from `*.github.io`, opened as a local file, or loaded with `?demo`. To publish it, go to **Settings → Pages**, set Source to *Deploy from a branch*, and choose `master` and `/docs`.

## Scan history (Django)

The Java tool shows the network right now. The `history/` app polls the Java tool's JSON API on a timer and stores every result in a database. It answers questions a single scan can't: when did the phone leave, what's new on the network today, and which devices are always present.

![Scan history dashboard](docs/history-dashboard.png)

```
 Java scanner (--web)          Django app (history/)
 ping sweep + arp -a   JSON   poll_scanner  ->  SQLite / PostgreSQL
 system_profiler       ---->  (every 60 s)       Scan, Device, Sighting
 GET /api/scan                                   dashboard, device pages, admin
```

The two sides are split deliberately. Java does the OS-level scanning and exposes a small JSON contract. Python handles storage and history. Neither side imports the other.

**Features**
- Dashboard with online/offline status, a presence strip for each device across the last 48 scans, and filters by type and text
- A page for each device with a longer presence strip, a join/leave/IP-change event log, and a field for giving it your own name (for example "John's iPhone")
- Devices seen for the first time are flagged as **new**, and the poller prints them as it finds them
- Failed polls (scanner not running, timeout) are recorded, so gaps show up in the history instead of looking like devices leaving
- The Django admin site, for browsing raw scans and sightings

**Run it** (Python 3.8+; on Python 3.8 or 3.9, pip installs Django 4.2 instead of 5.x)

```sh
cd history
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
export SCANHISTORY_TZ=America/Denver        # show times in your zone (default UTC)

# terminal 1: the Java scanner
(cd .. && ./build.sh && java -cp out NetworkScannerApp --web)

# terminal 2: record a scan every 60 seconds
python manage.py poll_scanner               # --interval 300, --once, --url ...

# terminal 3: the history UI at http://localhost:8000
python manage.py runserver
```

To try the UI without scanning anything, load invented history with `python manage.py seed_demo`. For the admin site, create a login with `python manage.py createsuperuser`. To use PostgreSQL instead of SQLite, set `POSTGRES_DB` (plus `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`) and `pip install psycopg`.

![Device history page](docs/history-device.png)

## Testing and CI

GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every push:
- **Java:** compiles with `javac --release 8`, so any API newer than Java 8 fails the build, then starts the web server and checks `/` and `/api/scan`.
- **Django:** runs the test suite on Python 3.8 (Django 4.2) and 3.12 (Django 5.x), and fails if a model change has no migration.

The Django tests cover parsing Java's nanosecond timestamps, de-duplicating devices across scans, presence strips, the event log, the views, and `poll_scanner` against a stand-in HTTP server.

```sh
cd history && python manage.py test
```

## Limitations

- **Bluetooth shows paired devices only.** `system_profiler` doesn't discover nearby unpaired devices. That would need CoreBluetooth, and even then macOS exposes per-Mac UUIDs instead of real addresses.
- **Private MACs can't be traced to a vendor.** They're random by design, and a device may rotate them.
- **Sleeping phones may be missed.** An iPhone with a locked screen can be slow to answer ARP. Wake it and scan again.
- Only scan networks you own or are authorized to scan.

## Project layout

```
src/
  NetworkScannerApp.java   entry point (CLI and --web)
  WifiScanner.java         ping sweep + arp -a
  BluetoothScanner.java    system_profiler parser
  DiscoveredDevice.java    model + JSON
  WebServer.java           built-in HTTP server
docs/
  index.html               web UI (also the GitHub Pages demo)
build.sh
history/                   Django scan-history app
  devices/models.py        Scan, Device, Sighting
  devices/ingest.py        turns /api/scan JSON into rows
  devices/views.py         dashboard, device page, presence and events
  devices/management/commands/
    poll_scanner.py        polls the Java API on a timer
    seed_demo.py           loads invented history for trying the UI
  devices/tests.py
.github/workflows/ci.yml   Java + Django CI
```
