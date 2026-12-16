# Mac Network Scanner

A small, dependency-free Java tool that lists the devices on your local Wi-Fi/LAN and the Bluetooth devices paired with your Mac. You can use it from the terminal or through a local web UI.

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
```
