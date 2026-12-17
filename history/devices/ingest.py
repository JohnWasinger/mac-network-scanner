"""Turns one JSON result from the Java scanner's /api/scan into database rows."""
import datetime
import json
import urllib.request

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import Device, Scan, Sighting

UNKNOWN_NAMES = {"", "Unknown Wi-Fi Device"}


def fetch_scan(url, timeout=120):
    """GET the scanner API and return the decoded JSON. Raises on any failure."""
    # Talk to localhost directly, even if an HTTP proxy is configured.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_scan_time(value):
    """Parse the Java side's Instant (e.g. 2026-12-16T17:22:04.649493150Z).

    Java prints up to nine fractional digits; Python keeps six, so trim the rest.
    Falls back to the current time if the value is missing or unreadable.
    """
    if value:
        text = str(value)
        if "." in text:
            head, frac = text.split(".", 1)
            digits = "".join(c for c in frac if c.isdigit())
            suffix = frac[len(digits):]
            text = "{}.{}{}".format(head, digits[:6], suffix)
        parsed = parse_datetime(text)
        if parsed is not None:
            if timezone.is_naive(parsed):
                parsed = timezone.make_aware(parsed, datetime.timezone.utc)
            return parsed
    return timezone.now()


def normalize_mac(mac):
    return (mac or "").strip().lower()


@transaction.atomic
def record_scan(payload):
    """Store one scan result. Returns (scan, list_of_new_devices)."""
    when = parse_scan_time(payload.get("scannedAt"))
    devices = payload.get("devices") or []
    scan = Scan.objects.create(
        started_at=when,
        duration_ms=payload.get("durationMs"),
        device_count=len(devices),
        ok=True,
    )

    new_devices = []
    seen_ids = set()
    for item in devices:
        kind = item.get("type") or Device.WIFI
        mac = normalize_mac(item.get("mac"))
        if not mac:
            continue
        name = item.get("name") or ""
        ip = item.get("ip") or None

        device, created = Device.objects.get_or_create(
            kind=kind,
            mac=mac,
            defaults={
                "name": name,
                "last_ip": ip,
                "private_mac": bool(item.get("privateMac")),
                "first_seen": when,
                "last_seen": when,
            },
        )
        if created:
            new_devices.append(device)
        else:
            # Keep a real hostname if this scan only reported "Unknown".
            if name not in UNKNOWN_NAMES or device.name in UNKNOWN_NAMES:
                device.name = name
            if ip:
                device.last_ip = ip
            device.private_mac = bool(item.get("privateMac"))
            if when > device.last_seen:
                device.last_seen = when
            device.save()

        if device.pk in seen_ids:      # same address listed twice in one scan
            continue
        seen_ids.add(device.pk)
        Sighting.objects.create(scan=scan, device=device, ip=ip, name=name)

    return scan, new_devices


def record_failure(error, when=None):
    """Store a scan attempt that failed, so gaps show up in the history."""
    return Scan.objects.create(started_at=when or timezone.now(), ok=False, error=str(error)[:2000])
