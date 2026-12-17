"""Data model: each poll of the Java scanner is a Scan; each device found in a
scan is a Sighting; a Device is one hardware address seen at least once."""
from django.db import models


class Scan(models.Model):
    started_at = models.DateTimeField(db_index=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    device_count = models.PositiveIntegerField(default=0)
    ok = models.BooleanField(default=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        status = "{} devices".format(self.device_count) if self.ok else "failed"
        return "Scan at {:%Y-%m-%d %H:%M:%S} ({})".format(self.started_at, status)


class Device(models.Model):
    WIFI = "Wi-Fi"
    BLUETOOTH = "Bluetooth"
    KIND_CHOICES = [(WIFI, "Wi-Fi"), (BLUETOOTH, "Bluetooth")]

    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    mac = models.CharField("MAC / address", max_length=32)
    name = models.CharField("reported name", max_length=200, blank=True)
    label = models.CharField(max_length=100, blank=True,
                             help_text="Your own name for this device, e.g. 'John's iPhone'.")
    last_ip = models.GenericIPAddressField("last IP", null=True, blank=True)
    private_mac = models.BooleanField("private MAC", default=False)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-last_seen"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "mac"], name="unique_device_address"),
        ]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.label or self.name or self.mac


class Sighting(models.Model):
    scan = models.ForeignKey(Scan, on_delete=models.CASCADE, related_name="sightings")
    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name="sightings")
    ip = models.GenericIPAddressField(null=True, blank=True)
    name = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["scan", "device"], name="one_sighting_per_scan"),
        ]

    def __str__(self):
        return "{} in {}".format(self.device, self.scan)
