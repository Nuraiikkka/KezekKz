from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import DoctorTimeOff, TimeSlot

SLOT_DAYS = 14
_last_refresh = {"day": None}


def _minutes(t):
    return t.hour * 60 + t.minute


def _blocked(doctor, day, start_min, end_min, time_off):
    if doctor.break_start and doctor.break_end:
        if start_min < _minutes(doctor.break_end) and end_min > _minutes(doctor.break_start):
            return True
    for off in time_off:
        if off.date_from <= day <= off.date_to:
            if off.start_time is None or off.end_time is None:
                return True
            if start_min < _minutes(off.end_time) and end_min > _minutes(off.start_time):
                return True
    return False


def ensure_slots(doctor, days=SLOT_DAYS):
    if not doctor.is_active or not doctor.specialty.is_active or not doctor.clinic.is_active:
        return 0
    step = doctor.specialty.visit_minutes
    if step <= 0:
        return 0
    today = timezone.localdate()
    now = timezone.now()
    work_days = doctor.work_day_numbers()
    time_off = list(doctor.time_off.filter(date_to__gte=today))
    known = set(doctor.slots.filter(start__gte=now - timedelta(days=1)).values_list("start", flat=True))
    start_min = _minutes(doctor.work_start)
    end_min = _minutes(doctor.work_end)
    new_slots = []
    for offset in range(days):
        day = today + timedelta(days=offset)
        if day.weekday() not in work_days:
            continue
        cursor = start_min
        while cursor + step <= end_min:
            slot_end = cursor + step
            if not _blocked(doctor, day, cursor, slot_end, time_off):
                start = timezone.make_aware(datetime.combine(day, datetime.min.time()) + timedelta(minutes=cursor))
                if start > now and start not in known:
                    new_slots.append(TimeSlot(doctor=doctor, start=start, end=start + timedelta(minutes=step)))
            cursor += step
    TimeSlot.objects.bulk_create(new_slots)
    return len(new_slots)


def drop_free_future_slots(doctor, from_day=None):
    qs = doctor.slots.filter(is_booked=False, start__gt=timezone.now())
    if from_day is not None:
        qs = qs.filter(start__date__gte=from_day)
    return qs.delete()[0]


def apply_time_off(off):
    qs = off.doctor.slots.filter(start__date__gte=off.date_from, start__date__lte=off.date_to, start__gt=timezone.now())
    removed = 0
    booked = 0
    for slot in qs:
        local = timezone.localtime(slot.start)
        s = local.hour * 60 + local.minute
        e = s + int((slot.end - slot.start).total_seconds() // 60)
        if off.start_time is not None and off.end_time is not None:
            if not (s < _minutes(off.end_time) and e > _minutes(off.start_time)):
                continue
        if slot.is_booked:
            booked += 1
        else:
            slot.delete()
            removed += 1
    return removed, booked


def refresh_all_slots_if_needed():
    if getattr(settings, "TESTING", False):
        return
    today = timezone.localdate()
    if _last_refresh["day"] == today:
        return
    _last_refresh["day"] = today
    from .models import Doctor

    for doctor in Doctor.objects.filter(is_active=True).select_related("specialty", "clinic"):
        ensure_slots(doctor)
