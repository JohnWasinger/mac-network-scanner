from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .models import Device, Scan, Sighting

KIND_FILTERS = {"wifi": Device.WIFI, "bluetooth": Device.BLUETOOTH}


def presence_strips(devices, scans):
    """For each device, one cell per scan (oldest first):
    'on' = seen, 'off' = missing, 'fail' = the scan itself failed,
    'none' = before the device was first seen."""
    scan_ids = [s.pk for s in scans]
    seen = set(
        Sighting.objects.filter(scan_id__in=scan_ids, device__in=devices)
        .values_list("device_id", "scan_id")
    )
    strips = {}
    for device in devices:
        cells = []
        for scan in scans:
            if scan.started_at < device.first_seen:
                state = "none"
            elif not scan.ok:
                state = "fail"
            elif (device.pk, scan.pk) in seen:
                state = "on"
            else:
                state = "off"
            cells.append({"state": state, "time": scan.started_at})
        strips[device.pk] = cells
    return strips


def device_events(device, max_scans=500):
    """Join / leave / IP-change events for one device, newest first,
    worked out by walking the successful scans in time order."""
    scans = list(
        Scan.objects.filter(ok=True, started_at__gte=device.first_seen)
        .order_by("-started_at")[:max_scans]
    )
    scans.reverse()
    sightings = {
        s.scan_id: s for s in Sighting.objects.filter(device=device, scan__in=scans)
    }
    events = []
    was_present, last_ip = False, None
    for scan in scans:
        sighting = sightings.get(scan.pk)
        if sighting and not was_present:
            events.append({"time": scan.started_at, "kind": "joined",
                           "text": "Joined" + (" at {}".format(sighting.ip) if sighting.ip else "")})
        elif sighting and sighting.ip and last_ip and sighting.ip != last_ip:
            events.append({"time": scan.started_at, "kind": "ip",
                           "text": "IP changed {} → {}".format(last_ip, sighting.ip)})
        elif not sighting and was_present:
            events.append({"time": scan.started_at, "kind": "left", "text": "Left the network"})
        was_present = sighting is not None
        if sighting and sighting.ip:
            last_ip = sighting.ip
    events.reverse()
    return events


def latest_ok_scan():
    return Scan.objects.filter(ok=True).order_by("-started_at").first()


def dashboard(request):
    kind = KIND_FILTERS.get(request.GET.get("type", ""))
    query = request.GET.get("q", "").strip()

    devices = Device.objects.all()
    if kind:
        devices = devices.filter(kind=kind)
    if query:
        devices = devices.filter(
            Q(name__icontains=query) | Q(label__icontains=query)
            | Q(mac__icontains=query) | Q(last_ip__icontains=query)
        )
    devices = list(devices)

    latest = latest_ok_scan()
    online_ids = set()
    if latest:
        online_ids = set(latest.sightings.values_list("device_id", flat=True))

    strip_scans = list(Scan.objects.order_by("-started_at")[:settings.SCANHISTORY_STRIP_SCANS])
    strip_scans.reverse()
    strips = presence_strips(devices, strip_scans)

    new_since = timezone.now() - timedelta(hours=24)
    rows = [
        {
            "device": d,
            "online": d.pk in online_ids,
            "is_new": d.first_seen >= new_since,
            "strip": strips.get(d.pk, []),
        }
        for d in devices
    ]
    rows.sort(key=lambda r: (not r["online"], -r["device"].last_seen.timestamp()))

    all_devices = Device.objects.all()
    context = {
        "rows": rows,
        "latest": latest,
        "last_attempt": Scan.objects.order_by("-started_at").first(),
        "stats": {
            "online": len(online_ids),
            "known": all_devices.count(),
            "new_24h": all_devices.filter(first_seen__gte=new_since).count(),
            "scans": Scan.objects.count(),
            "failed": Scan.objects.filter(ok=False).count(),
        },
        "kind": request.GET.get("type", ""),
        "query": query,
        "strip_count": len(strip_scans),
    }
    return render(request, "devices/dashboard.html", context)


@require_http_methods(["GET", "POST"])
def device_detail(request, pk):
    device = get_object_or_404(Device, pk=pk)
    if request.method == "POST":
        device.label = request.POST.get("label", "").strip()[:100]
        device.save(update_fields=["label"])
        return redirect("device_detail", pk=device.pk)

    strip_scans = list(Scan.objects.order_by("-started_at")[:settings.SCANHISTORY_STRIP_SCANS * 3])
    strip_scans.reverse()
    latest = latest_ok_scan()
    context = {
        "device": device,
        "online": bool(latest and latest.sightings.filter(device=device).exists()),
        "strip": presence_strips([device], strip_scans)[device.pk],
        "strip_count": len(strip_scans),
        "events": device_events(device)[:100],
        "sighting_count": device.sightings.count(),
    }
    return render(request, "devices/device_detail.html", context)
