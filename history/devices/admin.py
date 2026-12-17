from django.contrib import admin

from .models import Device, Scan, Sighting


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("display_name", "kind", "last_ip", "mac", "private_mac", "first_seen", "last_seen")
    list_editable = ()
    list_filter = ("kind", "private_mac")
    search_fields = ("name", "label", "mac", "last_ip")
    readonly_fields = ("first_seen", "last_seen")


@admin.register(Scan)
class ScanAdmin(admin.ModelAdmin):
    list_display = ("started_at", "ok", "device_count", "duration_ms")
    list_filter = ("ok",)
    date_hierarchy = "started_at"


@admin.register(Sighting)
class SightingAdmin(admin.ModelAdmin):
    list_display = ("device", "scan", "ip", "name")
    list_select_related = ("device", "scan")
    search_fields = ("device__name", "device__label", "device__mac", "ip")
