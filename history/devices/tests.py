import datetime
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .ingest import parse_scan_time, record_failure, record_scan
from .models import Device, Scan, Sighting
from .views import device_events, presence_strips

UTC = datetime.timezone.utc


def payload(when, *devices):
    return {"scannedAt": when, "durationMs": 4200, "devices": list(devices)}


def wifi(ip, mac, name="Unknown Wi-Fi Device", private=False):
    return {"type": "Wi-Fi", "name": name, "ip": ip, "mac": mac, "privateMac": private}


ROUTER = wifi("192.168.1.1", "a4:91:b1:0c:22:10", "router.home.local")
PHONE = wifi("192.168.1.104", "6e:1f:83:d2:7a:4b", private=True)
KEYBOARD = {"type": "Bluetooth", "name": "Magic Keyboard", "ip": None, "mac": "F0:18:98:6B:3C:52", "privateMac": False}


class ParseTimeTests(TestCase):
    def test_java_nanosecond_instant(self):
        t = parse_scan_time("2026-12-16T17:22:04.649493150Z")
        self.assertEqual(t, datetime.datetime(2026, 12, 16, 17, 22, 4, 649493, tzinfo=UTC))

    def test_instant_without_fraction(self):
        self.assertEqual(parse_scan_time("2026-12-16T17:22:04Z"),
                         datetime.datetime(2026, 12, 16, 17, 22, 4, tzinfo=UTC))

    def test_missing_or_bad_value_falls_back_to_now(self):
        for value in (None, "", "not a date"):
            self.assertIsNotNone(parse_scan_time(value).tzinfo)


class RecordScanTests(TestCase):
    def test_first_scan_creates_devices_and_sightings(self):
        scan, new = record_scan(payload("2026-12-16T10:00:00Z", ROUTER, PHONE, KEYBOARD))
        self.assertEqual(scan.device_count, 3)
        self.assertEqual(len(new), 3)
        self.assertEqual(Sighting.objects.count(), 3)
        phone = Device.objects.get(mac="6e:1f:83:d2:7a:4b")
        self.assertTrue(phone.private_mac)

    def test_repeat_scan_updates_instead_of_duplicating(self):
        record_scan(payload("2026-12-16T10:00:00Z", ROUTER, PHONE))
        moved = dict(PHONE, ip="192.168.1.150")
        _, new = record_scan(payload("2026-12-16T10:01:00Z", ROUTER, moved))
        self.assertEqual(new, [])
        self.assertEqual(Device.objects.count(), 2)
        phone = Device.objects.get(mac=PHONE["mac"])
        self.assertEqual(phone.last_ip, "192.168.1.150")
        self.assertEqual(phone.first_seen, datetime.datetime(2026, 12, 16, 10, 0, tzinfo=UTC))
        self.assertEqual(phone.last_seen, datetime.datetime(2026, 12, 16, 10, 1, tzinfo=UTC))

    def test_mac_case_is_normalized(self):
        record_scan(payload("2026-12-16T10:00:00Z", KEYBOARD))
        record_scan(payload("2026-12-16T10:01:00Z", dict(KEYBOARD, mac=KEYBOARD["mac"].lower())))
        self.assertEqual(Device.objects.count(), 1)
        self.assertEqual(Device.objects.get().mac, "f0:18:98:6b:3c:52")

    def test_known_hostname_is_not_replaced_by_unknown(self):
        record_scan(payload("2026-12-16T10:00:00Z", ROUTER))
        record_scan(payload("2026-12-16T10:01:00Z", dict(ROUTER, name="Unknown Wi-Fi Device")))
        self.assertEqual(Device.objects.get().name, "router.home.local")

    def test_duplicate_address_in_one_scan_is_recorded_once(self):
        scan, _ = record_scan(payload("2026-12-16T10:00:00Z", ROUTER, ROUTER))
        self.assertEqual(scan.sightings.count(), 1)

    def test_failure_is_recorded(self):
        record_failure(ConnectionRefusedError("refused"))
        scan = Scan.objects.get()
        self.assertFalse(scan.ok)
        self.assertIn("refused", scan.error)


class HistoryTests(TestCase):
    def setUp(self):
        record_scan(payload("2026-12-16T10:00:00Z", ROUTER))
        record_scan(payload("2026-12-16T10:01:00Z", ROUTER, PHONE))
        record_failure("timeout", when=datetime.datetime(2026, 12, 16, 10, 2, tzinfo=UTC))
        record_scan(payload("2026-12-16T10:03:00Z", ROUTER, dict(PHONE, ip="192.168.1.150")))
        record_scan(payload("2026-12-16T10:04:00Z", ROUTER))
        self.router = Device.objects.get(mac=ROUTER["mac"])
        self.phone = Device.objects.get(mac=PHONE["mac"])

    def test_presence_strip_states(self):
        scans = list(Scan.objects.order_by("started_at"))
        strip = presence_strips([self.phone], scans)[self.phone.pk]
        self.assertEqual([c["state"] for c in strip], ["none", "on", "fail", "on", "off"])

    def test_events_show_join_ip_change_and_leave(self):
        texts = [e["text"] for e in reversed(device_events(self.phone))]
        self.assertEqual(texts, [
            "Joined at 192.168.1.104",
            "IP changed 192.168.1.104 → 192.168.1.150",
            "Left the network",
        ])

    def test_dashboard_lists_devices_online_first(self):
        resp = self.client.get(reverse("dashboard"))
        self.assertEqual(resp.status_code, 200)
        rows = resp.context["rows"]
        self.assertEqual(rows[0]["device"], self.router)
        self.assertTrue(rows[0]["online"])
        self.assertFalse(rows[1]["online"])
        self.assertEqual(resp.context["stats"]["failed"], 1)

    def test_dashboard_filters(self):
        resp = self.client.get(reverse("dashboard"), {"q": "router"})
        self.assertEqual([r["device"] for r in resp.context["rows"]], [self.router])
        resp = self.client.get(reverse("dashboard"), {"type": "bluetooth"})
        self.assertEqual(resp.context["rows"], [])

    def test_device_page_and_label(self):
        url = reverse("device_detail", args=[self.phone.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        resp = self.client.post(url, {"label": "John's iPhone"})
        self.assertRedirects(resp, url)
        self.phone.refresh_from_db()
        self.assertEqual(self.phone.display_name, "John's iPhone")


class PollCommandTests(TestCase):
    """Runs poll_scanner --once against a stand-in for the Java /api/scan."""

    def serve(self, body, status=200):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        return "http://127.0.0.1:{}/api/scan".format(server.server_port)

    def test_poll_once_records_scan_and_reports_new(self):
        url = self.serve(payload("2026-12-16T10:00:00.123456789Z", ROUTER, PHONE))
        out = io.StringIO()
        call_command("poll_scanner", "--once", "--url", url, stdout=out)
        self.assertEqual(Scan.objects.filter(ok=True).count(), 1)
        self.assertEqual(Device.objects.count(), 2)
        self.assertIn("2 devices (2 new)", out.getvalue())
        self.assertIn("NEW", out.getvalue())

    def test_poll_once_records_failure_when_scanner_down(self):
        err = io.StringIO()
        call_command("poll_scanner", "--once", "--url", "http://127.0.0.1:9/api/scan", stdout=io.StringIO(), stderr=err)
        self.assertEqual(Scan.objects.filter(ok=False).count(), 1)
        self.assertIn("scan failed", err.getvalue())
