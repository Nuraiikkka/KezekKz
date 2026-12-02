from datetime import timedelta

from django.utils import timezone

from apps.clinics.models import Doctor, Specialty, TimeSlot

from .models import Appointment, Patient, Payment
from .test_smart_features import SmartFeaturesBase


class VisitsJournalTests(SmartFeaturesBase):
    def setUp(self):
        super().setUp()
        self.staff()
        self.today = timezone.localdate()

    def visit(self, patient, day_offset, status, doctor=None, hour=10):
        doctor = doctor or self.doctor
        start = timezone.make_aware(timezone.datetime.combine(self.today + timedelta(days=day_offset), timezone.datetime.min.time())) + timedelta(hours=hour, minutes=len(Appointment.objects.all()))
        slot = TimeSlot.objects.create(doctor=doctor, start=start, end=start + timedelta(minutes=15), is_booked=True)
        return Appointment.objects.create(patient=patient, doctor=doctor, slot=slot, urgency="routine", queue_number=1, status=status)

    def get(self, **params):
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return self.client.get(f"/api/staff/visits/?{query}")

    def test_range_includes_both_ends_and_excludes_outside(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        self.visit(p, -10, "completed")
        inside_a = self.visit(p, -3, "completed")
        inside_b = self.visit(p, -1, "no_show")
        self.visit(p, 5, "booked")
        result = self.get(date_from=(self.today - timedelta(days=3)).isoformat(), date_to=(self.today - timedelta(days=1)).isoformat())
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["count"], 2)
        self.assertEqual({r["id"] for r in result.data["results"]}, {inside_a.id, inside_b.id})

    def test_default_is_today(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        self.visit(p, 0, "booked")
        self.visit(p, 1, "booked")
        self.assertEqual(self.get().data["count"], 1)

    def test_swapped_dates_are_fixed(self):
        a = self.today.isoformat()
        b = (self.today - timedelta(days=2)).isoformat()
        self.assertEqual(self.get(date_from=a, date_to=b).status_code, 200)

    def test_bad_dates_and_too_long_period(self):
        self.assertEqual(self.get(date_from="31-12-2026").status_code, 400)
        far = (self.today - timedelta(days=500)).isoformat()
        self.assertEqual(self.get(date_from=far, date_to=self.today.isoformat()).status_code, 400)

    def test_summary_counts_the_whole_period_not_only_the_page(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        q = Patient.objects.create(full_name="Bek", phone="+77000000012")
        for i in range(7):
            self.visit(p if i % 2 else q, 0, "completed", hour=8)
        self.visit(p, 0, "no_show", hour=15)
        self.visit(q, 0, "cancelled", hour=16)
        result = self.get(page_size=5, page=1)
        self.assertEqual(len(result.data["results"]), 5)
        self.assertEqual(result.data["pages"], 2)
        summary = result.data["summary"]
        self.assertEqual(summary["total"], 9)
        self.assertEqual(summary["patients"], 2)
        self.assertEqual(summary["completed"], 7)
        self.assertEqual(summary["no_show"], 1)
        self.assertEqual(summary["cancelled"], 1)

    def test_second_page_and_page_out_of_range(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        for i in range(7):
            self.visit(p, 0, "completed", hour=8)
        second = self.get(page_size=5, page=2)
        self.assertEqual(len(second.data["results"]), 2)
        far = self.get(page_size=5, page=99)
        self.assertEqual(far.data["page"], 2)
        self.assertEqual(self.get(page="abc").status_code, 400)

    def test_filters_by_doctor_status_and_search(self):
        other = Doctor.objects.create(clinic=self.clinic, specialty=self.doctor.specialty, full_name="Dr Other", room="9")
        a = Patient.objects.create(full_name="Aizhan Test", phone="+77000000021")
        b = Patient.objects.create(full_name="Bolat Demo", phone="+77000000022")
        self.visit(a, 0, "completed", doctor=self.doctor, hour=8)
        self.visit(b, 0, "no_show", doctor=other, hour=9)
        self.assertEqual(self.get(doctor=other.id).data["count"], 1)
        self.assertEqual(self.get(status="no_show").data["count"], 1)
        self.assertEqual(self.get(q="aizhan").data["count"], 1)
        self.assertEqual(self.get(q="77000000022").data["count"], 1)
        self.assertEqual(self.get(status="active").data["count"], 0)

    def test_revenue_counts_only_paid(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        paid = self.visit(p, 0, "completed", hour=8)
        unpaid = self.visit(p, 0, "completed", hour=9)
        Payment.objects.create(appointment=paid, method="cash", amount=12000, status="paid", receipt_number="R1")
        Payment.objects.create(appointment=unpaid, method="cash", amount=7000, status="pending", receipt_number="R2")
        self.assertEqual(self.get().data["summary"]["revenue"], 12000)

    def test_old_unfinished_visits_are_closed_in_the_journal(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        self.visit(p, -2, "in_progress")
        result = self.get(date_from=(self.today - timedelta(days=2)).isoformat(), date_to=(self.today - timedelta(days=2)).isoformat())
        self.assertEqual(result.data["results"][0]["status"], "completed")

    def test_needs_staff_login(self):
        self.client.credentials()
        self.assertEqual(self.get().status_code, 401)

    def test_stats_accept_a_date_range(self):
        p = Patient.objects.create(full_name="Aru", phone="+77000000011")
        self.visit(p, -3, "completed")
        self.visit(p, -20, "completed")
        result = self.client.get(f"/api/staff/stats/?date_from={(self.today - timedelta(days=5)).isoformat()}&date_to={self.today.isoformat()}")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.data["total"], 1)
