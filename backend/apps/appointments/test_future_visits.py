from datetime import timedelta

from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.appointments.models import Appointment
from apps.appointments.queue import get_queue_info
from apps.appointments.tests import BaseTest


class FutureVisitTests(BaseTest):
    def book_in_days(self, days):
        self.slots[0].start += timedelta(days=days)
        self.slots[0].end += timedelta(days=days)
        self.slots[0].save()
        self.assertEqual(self.book(self.slots[0]).status_code, 201)
        return Appointment.objects.get()

    def login(self):
        user = User.objects.create_user("reception", password="x", is_staff=True)
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + token.key)

    def test_future_visit_is_not_today(self):
        appointment = self.book_in_days(3)
        self.assertFalse(get_queue_info(appointment)["is_today"])

    def test_staff_cannot_start_future_visit(self):
        appointment = self.book_in_days(3)
        self.login()
        for status in ("in_progress", "completed"):
            response = self.client.patch(f"/api/staff/appointments/{appointment.id}/", {"status": status})
            self.assertEqual(response.status_code, 400)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, "booked")

    def test_staff_can_start_today_visit(self):
        self.slots[0].start = timezone.now() + timedelta(minutes=1)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.assertEqual(self.book(self.slots[0]).status_code, 201)
        appointment = Appointment.objects.get()
        self.login()
        response = self.client.patch(f"/api/staff/appointments/{appointment.id}/", {"status": "in_progress"})
        self.assertEqual(response.status_code, 200)

    def test_checkin_message_follows_language(self):
        appointment = self.book_in_days(3)
        response = self.client.post(f"/api/appointments/{appointment.token}/arrive/", HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Отметиться", response.data["status"][0])


class WalkInTests(BaseTest):
    def setUp(self):
        super().setUp()
        from datetime import time

        from apps.clinics.models import DoctorDay

        for weekday in range(7):
            DoctorDay.objects.create(doctor=self.doctor, weekday=weekday, start_time=time(0, 0), end_time=time(23, 59))

    def login(self):
        user = User.objects.create_user("reception", password="x", is_staff=True)
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + token.key)

    def test_walk_in_needs_login(self):
        response = self.client.post("/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "A", "phone": "+77011111111"})
        self.assertEqual(response.status_code, 401)

    def test_walk_in_goes_to_end_of_queue_and_is_checked_in(self):
        self.slots[0].start = timezone.now() + timedelta(minutes=1)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.book(self.slots[0])
        self.login()
        response = self.client.post(
            "/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "Walk In", "phone": "+77012223344"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        walk = Appointment.objects.get(id=response.data["id"])
        self.assertEqual(walk.status, "checked_in")
        self.assertIsNone(walk.intake)
        self.assertGreaterEqual(walk.slot.start, self.slots[0].end)

    def test_two_walk_ins_do_not_clash(self):
        self.login()
        for phone in ("+77010000001", "+77010000002"):
            response = self.client.post(
                "/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "Walker", "phone": phone}, format="json"
            )
            self.assertEqual(response.status_code, 201, response.data)
        starts = list(Appointment.objects.values_list("slot__start", flat=True))
        self.assertEqual(len(set(starts)), 2)

    def test_walk_in_validates_phone(self):
        self.login()
        response = self.client.post("/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "W"}, format="json")
        self.assertEqual(response.status_code, 400)


class RescheduleTests(BaseTest):
    def test_move_to_other_slot_frees_old_one(self):
        self.assertEqual(self.book(self.slots[0]).status_code, 201)
        appointment = Appointment.objects.get()
        detail = self.client.get(f"/api/appointments/{appointment.token}/").json()
        self.assertEqual(detail["slot_id"], self.slots[0].id)
        response = self.client.post(f"/api/appointments/{appointment.token}/move/", {"slot_id": self.slots[2].id}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["slot_id"], self.slots[2].id)
        self.slots[0].refresh_from_db()
        self.slots[2].refresh_from_db()
        self.assertFalse(self.slots[0].is_booked)
        self.assertTrue(self.slots[2].is_booked)

    def test_cannot_move_to_taken_slot(self):
        self.book(self.slots[0])
        self.book(self.slots[1], phone="+77019998877")
        appointment = Appointment.objects.get(slot=self.slots[0])
        response = self.client.post(f"/api/appointments/{appointment.token}/move/", {"slot_id": self.slots[1].id}, format="json")
        self.assertEqual(response.status_code, 400)


class AuditAndBillTests(BaseTest):
    def setUp(self):
        super().setUp()
        self.slots[0].start = timezone.now() + timedelta(minutes=1)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.book(self.slots[0])
        self.appointment = Appointment.objects.get()
        user = User.objects.create_user("reception", password="x", is_staff=True)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=user).key)

    def patch(self, data):
        return self.client.patch(f"/api/staff/appointments/{self.appointment.id}/", data, format="json")

    def finish(self):
        self.patch({"status": "in_progress"})
        return self.patch({"status": "completed", "final_price": 8000})

    def test_huge_bill_is_rejected(self):
        self.patch({"status": "in_progress"})
        response = self.patch({"status": "completed", "final_price": 99999999})
        self.assertEqual(response.status_code, 400)

    def test_bill_can_be_voided_and_reissued_and_is_logged(self):
        self.assertEqual(self.finish().status_code, 200)
        voided = self.client.post(f"/api/staff/appointments/{self.appointment.id}/void-bill/")
        self.assertEqual(voided.status_code, 200)
        self.appointment.refresh_from_db()
        self.assertIsNone(self.appointment.final_price)
        self.assertEqual(self.patch({"status": "completed", "final_price": 9000}).status_code, 200)
        log = self.client.get(f"/api/staff/appointments/{self.appointment.id}/log/").json()
        actions = [row["action"] for row in log]
        self.assertIn("void_bill", actions)
        self.assertEqual(actions.count("bill"), 2)
        self.assertEqual(log[0]["actor"], "reception")

    def test_no_show_too_early_is_blocked_and_can_be_restored(self):
        far = self.slots[2]
        far.start = timezone.now() + timedelta(days=2)
        far.end = far.start + timedelta(minutes=15)
        far.save()
        self.assertEqual(self.book(far, phone="+77015550000").status_code, 201)
        future = Appointment.objects.get(slot=far)
        blocked = self.client.patch(f"/api/staff/appointments/{future.id}/", {"status": "no_show"}, format="json")
        self.assertEqual(blocked.status_code, 400)

        self.slots[0].start = timezone.now() - timedelta(minutes=5)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.assertEqual(self.patch({"status": "no_show"}).status_code, 200)
        restored = self.patch({"status": "booked"})
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.data["status"], "booked")
        self.slots[0].refresh_from_db()
        self.assertTrue(self.slots[0].is_booked)

    def test_restore_fails_when_slot_was_taken(self):
        self.slots[0].start = timezone.now() - timedelta(minutes=5)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.patch({"status": "no_show"})
        Appointment.objects.create(
            patient=self.appointment.patient, doctor=self.doctor, slot=self.slots[0], urgency="routine", queue_number=9
        )
        self.assertEqual(self.patch({"status": "booked"}).status_code, 400)

    def test_doctor_role_sees_only_own_patients_and_writes_notes(self):
        from apps.clinics.models import StaffProfile

        other = User.objects.create_user("drheart", password="x", is_staff=True)
        StaffProfile.objects.create(user=other, role="doctor", doctor=self.cardio_slot.doctor)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=other).key)
        response = self.patch({"status": "in_progress"})
        self.assertEqual(response.status_code, 403)
        queue = self.client.get(f"/api/staff/queue/?doctor={self.doctor.id}")
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.data, [])
        note = self.client.post(
            f"/api/staff/patients/{self.appointment.patient_id}/records/", {"kind": "note", "title": "Note", "text": "x"}, format="json"
        )
        self.assertEqual(note.status_code, 201)

    def test_admin_cannot_write_medical_notes(self):
        note = self.client.post(
            f"/api/staff/patients/{self.appointment.patient_id}/records/", {"kind": "note", "title": "Note", "text": "x"}, format="json"
        )
        self.assertEqual(note.status_code, 403)

    def test_bad_names_are_rejected(self):
        self.client.credentials()
        intake = self.make_intake()
        for name in ("<b>123</b> !!!", "12345", "A"):
            response = self.client.post(
                "/api/appointments/",
                {"intake_id": intake, "slot_id": self.slots[1].id, "patient": {"full_name": name, "phone": "+77019990000"}},
                format="json",
            )
            self.assertEqual(response.status_code, 400, name)

    def test_used_intake_message_is_localized(self):
        intake = self.make_intake()
        self.client.credentials()
        body = {"intake_id": intake, "slot_id": self.slots[1].id, "patient": {"full_name": "Aru Test", "phone": "+77019990000"}}
        self.client.post("/api/appointments/", body, format="json")
        body["slot_id"] = self.slots[2].id
        response = self.client.post("/api/appointments/", body, format="json", HTTP_ACCEPT_LANGUAGE="ru")
        self.assertEqual(response.status_code, 400)
        self.assertIn("анкета", response.json()["intake_id"][0].lower())
