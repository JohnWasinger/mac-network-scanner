"""Poll the Java scanner's JSON API on a timer and store each result.

    python manage.py poll_scanner                  # every 60 s, forever
    python manage.py poll_scanner --interval 300   # every 5 minutes
    python manage.py poll_scanner --once           # a single scan
"""
import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from devices.ingest import fetch_scan, record_failure, record_scan


class Command(BaseCommand):
    help = "Poll the Java scanner (java NetworkScannerApp --web) and record scan history."

    def add_arguments(self, parser):
        parser.add_argument("--url", default="http://localhost:8080/api/scan",
                            help="Scanner API URL (default: %(default)s)")
        parser.add_argument("--interval", type=int, default=60,
                            help="Seconds between scans (default: %(default)s)")
        parser.add_argument("--once", action="store_true", help="Run one scan and exit")

    def handle(self, *args, **opts):
        url, interval = opts["url"], max(10, opts["interval"])
        if not opts["once"]:
            self.stdout.write("Polling {} every {} s. Ctrl+C to stop.".format(url, interval))
        try:
            while True:
                started = time.monotonic()
                self.poll_once(url)
                if opts["once"]:
                    return
                time.sleep(max(0, interval - (time.monotonic() - started)))
        except KeyboardInterrupt:
            self.stdout.write("\nStopped.")

    def poll_once(self, url):
        stamp = timezone.localtime().strftime("%H:%M:%S")
        try:
            payload = fetch_scan(url)
        except Exception as exc:  # network error, bad JSON, scanner not running
            record_failure(exc)
            self.stderr.write("{}  scan failed: {}".format(stamp, exc))
            return

        scan, new_devices = record_scan(payload)
        self.stdout.write("{}  {} devices ({} new)".format(stamp, scan.device_count, len(new_devices)))
        for device in new_devices:
            where = device.last_ip or device.mac
            self.stdout.write(self.style.WARNING(
                "          NEW {:<9} {} ({})".format(device.kind, device.display_name, where)))
