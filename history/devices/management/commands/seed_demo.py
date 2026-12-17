"""Fill an empty database with invented scan history, for trying out the UI.

    python manage.py seed_demo            # 4 hours of scans, one every 5 minutes
    python manage.py seed_demo --reset    # wipe existing history first
"""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from devices.ingest import record_failure, record_scan
from devices.models import Device, Scan

# Invented devices: (type, name, ip, mac, private, chance of being present)
DEMO_DEVICES = [
    ("Wi-Fi", "router.home.local", "192.168.1.1", "a4:91:b1:0c:22:10", False, 1.0),
    ("Wi-Fi", "nas.home.local", "192.168.1.200", "00:11:32:7e:5d:a9", False, 1.0),
    ("Wi-Fi", "office-printer.home.local", "192.168.1.23", "3c:2a:f4:81:5e:07", False, 0.9),
    ("Wi-Fi", "living-room-tv.home.local", "192.168.1.57", "f0:b3:ec:44:19:c2", False, None),
    ("Wi-Fi", "Unknown Wi-Fi Device", "192.168.1.104", "6e:1f:83:d2:7a:4b", True, None),
    ("Wi-Fi", "Unknown Wi-Fi Device", "192.168.1.131", "22:c5:9e:10:b8:f3", True, 0.7),
    ("Wi-Fi", "Unknown Wi-Fi Device", "192.168.1.212", "b8:27:eb:3f:60:1d", False, 1.0),
    ("Bluetooth", "Magic Keyboard", None, "f0:18:98:6b:3c:52", False, 1.0),
    ("Bluetooth", "Wireless Headphones", None, "4c:87:5d:2a:91:e0", False, None),
]


class Command(BaseCommand):
    help = "Load invented scan history so the dashboard has something to show."

    def add_arguments(self, parser):
        parser.add_argument("--hours", type=int, default=4)
        parser.add_argument("--every", type=int, default=5, help="Minutes between scans")
        parser.add_argument("--reset", action="store_true", help="Delete existing history first")

    def handle(self, *args, **opts):
        if opts["reset"]:
            Scan.objects.all().delete()
            Device.objects.all().delete()
        elif Scan.objects.exists():
            raise CommandError("History already exists. Use --reset to replace it with demo data.")

        rng = random.Random(42)
        now = timezone.now().replace(second=0, microsecond=0)
        count = opts["hours"] * 60 // opts["every"]
        for i in range(count):
            when = now - timedelta(minutes=opts["every"] * (count - 1 - i))
            frac = i / max(1, count - 1)
            if i in (count // 3, count // 3 + 1):
                record_failure("Connection refused (scanner not running)", when=when)
                continue

            found = []
            for kind, name, ip, mac, private, chance in DEMO_DEVICES:
                if chance is None:
                    present = self.scripted(mac, frac)
                else:
                    present = rng.random() < chance
                if not present:
                    continue
                if mac == "6e:1f:83:d2:7a:4b" and frac > 0.55:
                    ip = "192.168.1.150"     # the phone picks up a new DHCP lease
                found.append({"type": kind, "name": name, "ip": ip, "mac": mac, "privateMac": private})
            record_scan({"scannedAt": when.isoformat(), "durationMs": rng.randint(3800, 5200), "devices": found})

        self.stdout.write(self.style.SUCCESS(
            "Loaded {} scans of invented data. Run `python manage.py runserver` and open http://localhost:8000/".format(count)))

    @staticmethod
    def scripted(mac, frac):
        """Devices that come and go on a schedule, so the strips tell a story."""
        if mac == "f0:b3:ec:44:19:c2":      # TV: on in the evening (last third)
            return frac > 0.66
        if mac == "6e:1f:83:d2:7a:4b":      # phone: leaves for an errand mid-way
            return not (0.42 < frac < 0.55)
        if mac == "4c:87:5d:2a:91:e0":      # headphones: a stretch of use
            return 0.15 < frac < 0.5
        return True
