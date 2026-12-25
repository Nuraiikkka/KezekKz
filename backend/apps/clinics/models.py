from datetime import time

from django.conf import settings
from django.db import models

from .lang import pick


class Clinic(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(unique=True)
    address = models.CharField(max_length=300, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    hours = models.CharField(max_length=120, blank=True)
    map_url = models.URLField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    translations = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.name

    @property
    def display_name(self):
        return pick(self, "name")

    @property
    def display_address(self):
        return pick(self, "address")

    @property
    def display_hours(self):
        return pick(self, "hours")


class Specialty(models.Model):
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="specialties")
    code = models.CharField(max_length=50)
    name = models.CharField(max_length=100)
    visit_minutes = models.IntegerField(default=20)
    price = models.IntegerField(default=8000)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "specialties"

    def __str__(self):
        return self.name


class Doctor(models.Model):
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="doctors")
    specialty = models.ForeignKey(Specialty, on_delete=models.CASCADE, related_name="doctors")
    full_name = models.CharField(max_length=200)
    room = models.CharField(max_length=20, blank=True)
    delay_minutes = models.IntegerField(default=0)
    is_active = models.BooleanField(default=True)
    work_start = models.TimeField(default=time(9, 0))
    work_end = models.TimeField(default=time(18, 0))
    break_start = models.TimeField(null=True, blank=True, default=time(13, 0))
    break_end = models.TimeField(null=True, blank=True, default=time(14, 0))
    work_days = models.CharField(max_length=20, default="0,1,2,3,4,5")
    photo = models.BinaryField(null=True, blank=True, editable=False)
    photo_type = models.CharField(max_length=30, blank=True, default="")
    photo_updated = models.DateTimeField(null=True, blank=True)
    translations = models.JSONField(default=dict, blank=True)

    def __str__(self):
        return self.full_name

    @property
    def display_name(self):
        return pick(self, "full_name")

    def work_day_numbers(self):
        return [int(x) for x in self.work_days.split(",") if x.strip().isdigit()]


class DoctorDay(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="days")
    weekday = models.IntegerField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_start = models.TimeField(null=True, blank=True)
    break_end = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["weekday"]
        constraints = [models.UniqueConstraint(fields=["doctor", "weekday"], name="one_schedule_per_weekday")]


class DoctorTimeOff(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="time_off")
    date_from = models.DateField()
    date_to = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date_from", "start_time"]


STAFF_ROLES = [("admin", "Administrator"), ("registrar", "Registrar"), ("doctor", "Doctor")]


class StaffProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    role = models.CharField(max_length=20, choices=STAFF_ROLES, default="registrar")
    full_name = models.CharField(max_length=200, blank=True)
    doctor = models.ForeignKey("Doctor", null=True, blank=True, on_delete=models.SET_NULL, related_name="staff_accounts")


class TimeSlot(models.Model):
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="slots")
    start = models.DateTimeField()
    end = models.DateTimeField()
    is_booked = models.BooleanField(default=False)

    class Meta:
        ordering = ["start"]

    def __str__(self):
        return f"{self.doctor} {self.start}"
