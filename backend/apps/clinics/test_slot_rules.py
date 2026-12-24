from datetime import datetime, time, timedelta

from django.test import TestCase
from django.utils import timezone

from apps.clinics.models import Clinic, Doctor, DoctorDay, Specialty, TimeSlot
from apps.clinics.schedule import ensure_slots


class BreakSlotTests(TestCase):
    def setUp(self):
        clinic = Clinic.objects.create(name="C", slug="c")
        specialty = Specialty.objects.create(clinic=clinic, code="cardiologist", name="Cardio", visit_minutes=25)
        self.doctor = Doctor.objects.create(clinic=clinic, specialty=specialty, full_name="D", room="1")
        for weekday in range(7):
            DoctorDay.objects.create(
                doctor=self.doctor,
                weekday=weekday,
                start_time=time(10, 0),
                end_time=time(18, 0),
                break_start=time(13, 0),
                break_end=time(14, 0),
            )

    def local_minutes(self, slot):
        local = timezone.localtime(slot.start)
        return local.hour * 60 + local.minute

    def test_no_slot_overlaps_break(self):
        ensure_slots(self.doctor)
        for slot in self.doctor.slots.all():
            start = self.local_minutes(slot)
            end = start + 25
            self.assertFalse(start < 14 * 60 and end > 13 * 60, slot.start)

    def test_stale_free_slot_in_break_is_removed(self):
        ensure_slots(self.doctor)
        day = timezone.localdate() + timedelta(days=2)
        start = timezone.make_aware(datetime.combine(day, time(12, 55)))
        bad = TimeSlot.objects.create(doctor=self.doctor, start=start, end=start + timedelta(minutes=25))
        ensure_slots(self.doctor)
        self.assertFalse(TimeSlot.objects.filter(id=bad.id).exists())

    def test_booked_slot_is_kept(self):
        day = timezone.localdate() + timedelta(days=2)
        start = timezone.make_aware(datetime.combine(day, time(12, 55)))
        kept = TimeSlot.objects.create(doctor=self.doctor, start=start, end=start + timedelta(minutes=25), is_booked=True)
        ensure_slots(self.doctor)
        self.assertTrue(TimeSlot.objects.filter(id=kept.id).exists())
