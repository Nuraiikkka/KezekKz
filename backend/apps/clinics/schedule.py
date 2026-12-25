from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import DoctorTimeOff, TimeSlot
from .holidays import is_holiday

SLOT_DAYS = 14
_last_refresh = {"day": None}


def _minutes(t):
    return t.hour * 60 + t.minute


def _blocked(break_start, break_end, day, start_min, end_min, time_off):
    if break_start and break_end:
        if start_min < _minutes(break_end) and end_min > _minutes(break_start):
            return True
    for off in time_off:
        if off.date_from <= day <= off.date_to:
            if off.start_time is None or off.end_time is None:
                return True
            if start_min < _minutes(off.end_time) and end_min > _minutes(off.start_time):
                return True
    return False


def day_rules(doctor):
    """Working hours by weekday: {weekday: (start, end, break_start, break_end)}."""
    rules = {d.weekday: (d.start_time, d.end_time, d.break_start, d.break_end) for d in doctor.days.all()}
    if rules:
        return rules
    return {day: (doctor.work_start, doctor.work_end, doctor.break_start, doctor.break_end) for day in doctor.work_day_numbers()}


def purge_invalid_slots(doctor, rules, time_off, now):
    removed = 0
    for slot in doctor.slots.filter(is_booked=False, start__gt=now):
        local = timezone.localtime(slot.start)
        rule = rules.get(local.weekday())
        start_min = local.hour * 60 + local.minute
        end_min = start_min + int((slot.end - slot.start).total_seconds() // 60)
        ok = rule is not None and not is_holiday(local.date()) and start_min >= _minutes(rule[0]) and end_min <= _minutes(rule[1])
        if ok and _blocked(rule[2], rule[3], local.date(), start_min, end_min, time_off):
            ok = False
        if not ok:
            slot.delete()
            removed += 1
    return removed


def ensure_slots(doctor, days=SLOT_DAYS):
    if not doctor.is_active or not doctor.specialty.is_active or not doctor.clinic.is_active:
        return 0
    step = doctor.specialty.visit_minutes
    if step <= 0:
        return 0
    today = timezone.localdate()
    now = timezone.now()
    rules = day_rules(doctor)
    time_off = list(doctor.time_off.filter(date_to__gte=today))
    purge_invalid_slots(doctor, rules, time_off, now)
    known = set(doctor.slots.filter(start__gte=now - timedelta(days=1)).values_list("start", flat=True))
    new_slots = []
    for offset in range(days):
        day = today + timedelta(days=offset)
        rule = rules.get(day.weekday())
        if rule is None or is_holiday(day):
            continue
        start_t, end_t, b_start, b_end = rule
        cursor = _minutes(start_t)
        end_min = _minutes(end_t)
        while cursor + step <= end_min:
            slot_end = cursor + step
            if not _blocked(b_start, b_end, day, cursor, slot_end, time_off):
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
