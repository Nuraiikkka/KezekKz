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
                "/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "W", "phone": phone}, format="json"
            )
            self.assertEqual(response.status_code, 201)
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
