from datetime import datetime, time, timedelta

from django.db import migrations
from django.utils import timezone

from apps.clinics.demo_schedules import DEMO_SCHEDULES, expand

DEFAULT = (time(9, 0), time(18, 0), time(13, 0), time(14, 0), "0,1,2,3,4,5")


def parse(value):
    return datetime.strptime(value, "%H:%M").time() if value else None


def fill(apps, schema_editor):
    Doctor = apps.get_model("clinics", "Doctor")
    DoctorDay = apps.get_model("clinics", "DoctorDay")
    TimeSlot = apps.get_model("clinics", "TimeSlot")
    for doctor in Doctor.objects.all():
        legacy = (doctor.work_start, doctor.work_end, doctor.break_start, doctor.break_end, doctor.work_days)
        changed = False
        if legacy == DEFAULT and doctor.full_name in DEMO_SCHEDULES:
            rows = expand(DEMO_SCHEDULES[doctor.full_name])
            changed = True
        else:
            rows = [
                (int(day), doctor.work_start.strftime("%H:%M"), doctor.work_end.strftime("%H:%M"),
                 doctor.break_start.strftime("%H:%M") if doctor.break_start else None,
                 doctor.break_end.strftime("%H:%M") if doctor.break_end else None)
                for day in doctor.work_days.split(",") if day.strip().isdigit()
            ]
        for day, start, end, b_start, b_end in rows:
            DoctorDay.objects.update_or_create(
                doctor=doctor, weekday=day,
                defaults={"start_time": parse(start), "end_time": parse(end), "break_start": parse(b_start), "break_end": parse(b_end)},
            )
        if changed:
            first = rows[0]
            doctor.work_start, doctor.work_end = parse(first[1]), parse(first[2])
            doctor.break_start, doctor.break_end = parse(first[3]), parse(first[4])
            doctor.work_days = ",".join(str(r[0]) for r in rows)
            doctor.save()
            TimeSlot.objects.filter(doctor=doctor, is_booked=False, start__gt=timezone.now()).delete()


class Migration(migrations.Migration):
    dependencies = [("clinics", "0005_doctor_days")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
