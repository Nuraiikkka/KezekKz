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
                "/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "Walker Test", "phone": phone}, format="json"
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


class IdentityAndFlowTests(BaseTest):
    def staff_login(self):
        user = User.objects.create_user("reception", password="x", is_staff=True)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=user).key)

    def post_booking(self, slot, name, phone="+77011234567", same=None, intake_id=None, conditions=""):
        data = {
            "intake_id": intake_id or self.make_intake(),
            "slot_id": slot.id,
            "patient": {"full_name": name, "phone": phone},
            "ack_103": True,
        }
        if same is not None:
            data["same_person"] = same
        return self.client.post("/api/appointments/", data, format="json", HTTP_ACCEPT_LANGUAGE="en")

    def test_same_phone_other_name_asks_first(self):
        self.assertEqual(self.post_booking(self.slots[0], "Aru Test").status_code, 201)
        response = self.post_booking(self.slots[1], "Another Person")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], ["phone_taken"])
        self.assertEqual(response.json()["masked_name"], [""])
        self.assertEqual(Appointment.objects.count(), 1)

    def test_same_person_needs_a_matching_name(self):
        self.post_booking(self.slots[0], "Aru Test")
        faked = self.post_booking(self.slots[1], "Totally Different", same=True)
        self.assertEqual(faked.json()["code"], ["phone_verify"])
        Appointment.objects.update(status="cancelled")
        ok = self.post_booking(self.slots[1], "Aru Tester", same=True)
        self.assertEqual(ok.status_code, 201)
        self.assertEqual(Appointment.objects.first().patient.full_name, "Aru Test")

    def test_other_person_gets_a_separate_card(self):
        self.post_booking(self.slots[0], "Aru Test")
        other = self.post_booking(self.slots[1], "Little Kid", same=False)
        self.assertEqual(other.status_code, 201)
        appointment = Appointment.objects.order_by("id").last()
        self.assertEqual(appointment.family_member.full_name, "Little Kid")
        self.assertEqual(appointment.patient.full_name, "Aru Test")

    def test_foreign_booking_does_not_write_into_the_card(self):
        from apps.appointments.models import Patient

        self.post_booking(self.slots[0], "Aru Test")
        intake = self.client.post(
            "/api/intake/",
            {"clinic": "test", "answers": {**__import__("apps.intake.tests", fromlist=["make_answers"]).make_answers(has_conditions="yes", conditions_text="penicillin allergy")}},
            format="json",
        ).data["id"]
        self.post_booking(self.slots[1], "Other Person", same=False, intake_id=intake)
        self.assertEqual(Patient.objects.get().conditions, "")

    def test_pin_only_from_first_booking(self):
        self.post_booking(self.slots[0], "Aru Test")
        self.post_booking(self.slots[1], "Other Person", same=False)
        second = Appointment.objects.order_by("id").last()
        first = Appointment.objects.order_by("id").first()
        refused = self.client.post("/api/patient/pin/", {"token": str(second.token), "pin": "4321"}, format="json")
        self.assertEqual(refused.status_code, 403)
        accepted = self.client.post("/api/patient/pin/", {"token": str(first.token), "pin": "4321"}, format="json")
        self.assertEqual(accepted.status_code, 201)

    def test_walk_in_phone_conflict(self):
        self.post_booking(self.slots[0], "Aru Test")
        self.staff_login()
        from datetime import time

        from apps.clinics.models import DoctorDay

        for weekday in range(7):
            DoctorDay.objects.create(doctor=self.doctor, weekday=weekday, start_time=time(0, 0), end_time=time(23, 59))
        body = {"doctor": self.doctor.id, "full_name": "Somebody Else", "phone": "+77011234567"}
        asked = self.client.post("/api/staff/walk-in/", body, format="json", HTTP_ACCEPT_LANGUAGE="en")
        self.assertEqual(asked.json()["code"], ["phone_taken"])
        ok = self.client.post("/api/staff/walk-in/", {**body, "same_person": True}, format="json")
        self.assertEqual(ok.status_code, 201)

    def test_done_needs_start_and_one_patient_at_a_time(self):
        self.slots[0].start = timezone.now() + timedelta(minutes=1)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.slots[1].start = self.slots[0].start + timedelta(minutes=15)
        self.slots[1].end = self.slots[1].start + timedelta(minutes=15)
        self.slots[1].save()
        self.post_booking(self.slots[0], "First Patient", phone="+77010000001")
        self.post_booking(self.slots[1], "Second Patient", phone="+77010000002")
        first, second = Appointment.objects.order_by("id")
        self.staff_login()
        done_early = self.client.patch(f"/api/staff/appointments/{first.id}/", {"status": "completed"}, format="json")
        self.assertEqual(done_early.status_code, 400)
        self.assertEqual(self.client.patch(f"/api/staff/appointments/{first.id}/", {"status": "in_progress"}, format="json").status_code, 200)
        busy = self.client.patch(f"/api/staff/appointments/{second.id}/", {"status": "in_progress"}, format="json")
        self.assertEqual(busy.status_code, 400)

    def test_emergency_flag_on_appointment(self):
        from apps.intake.tests import make_answers

        intake = self.client.post(
            "/api/intake/", {"clinic": "test", "answers": make_answers(reason="other", reason_text="не могу дышать")}, format="json"
        ).data["id"]
        self.assertEqual(self.post_booking(self.slots[0], "Aru Test", intake_id=intake).json()["emergency"], True)

    def test_combined_queue_lists_every_doctor(self):
        self.post_booking(self.slots[0], "Aru Test")
        self.staff_login()
        day = timezone.localtime(self.slots[0].start).date()
        response = self.client.get(f"/api/staff/queue/?doctor=all&date={day}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1)

    def test_dangerous_phrases(self):
        from apps.intake.danger import danger_flags

        self.assertIn("anaphylaxis", danger_flags({"reason_text": "Отёк горла после укуса пчелы"}))
        self.assertIn("crisis", danger_flags({"reason_text": "Не хочу жить"}))
        self.assertIn("crisis", danger_flags({"reason_text": "нет, не хочу жить"}))
        self.assertIn("crisis", danger_flags({"reason_text": "өмір сүргім келмейді"}))
        self.assertEqual(danger_flags({"reason_text": "нет суицидальных мыслей"}), [])

    def test_name_validation(self):
        from rest_framework.exceptions import ValidationError

        from apps.appointments.names import check_person_name

        for good in ["Нұрай Айтбазар", "Анна-Мария Ким", "Nuray O'Neil", "Анна Ю", "Айгерим Нурлановна Ли"]:
            self.assertEqual(check_person_name(good), good)
        for bad in ["N. A", "Нурай А.", "123 456", "Нурай", "", "А Б В", "Ann <b> Kim"]:
            with self.assertRaises(ValidationError):
                check_person_name(bad)

    def test_noise_text_is_rejected(self):
        from apps.intake.tests import make_answers

        answers = make_answers(reason="other", reason_text="ааааа")
        response = self.client.post("/api/intake/", {"clinic": "test", "answers": answers}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_booking_rules(self):
        self.assertEqual(self.post_booking(self.slots[0], "Aru Test").status_code, 201)
        again = self.post_booking(self.slots[1], "Aru Test")
        self.assertEqual(again.status_code, 400)
        self.assertEqual(again.json()["code"], ["same_doctor"])

    def test_server_requires_103_ack(self):
        from apps.intake.tests import make_answers

        intake = self.client.post("/api/intake/", {"clinic": "test", "answers": make_answers(red_flags=["chest_pain"])}, format="json").data["id"]
        data = {"intake_id": intake, "slot_id": self.slots[0].id, "patient": {"full_name": "Aru Test", "phone": "+77011234567"}}
        refused = self.client.post("/api/appointments/", data, format="json")
        self.assertEqual(refused.json()["code"], ["ack103"])
        data["ack_103"] = True
        self.assertNotIn("ack103", self.client.post("/api/appointments/", data, format="json").json().get("code", []))

    def test_head_injury_is_dangerous(self):
        from apps.intake.danger import danger_flags

        self.assertIn("neuro_emergency", danger_flags({"reason_text": "Ударился головой, рвота, двоится в глазах"}))

    def test_more_dangerous_phrases(self):
        from apps.intake.danger import danger_flags

        self.assertIn("severe_bleeding", danger_flags({"reason_text": "Беременна, 30 недель, пошла кровь"}))
        self.assertIn("swallowed_object", danger_flags({"reason_text": "Ребёнок проглотил батарейку"}))
        self.assertEqual(danger_flags({"reason_text": "Беременна, нет кровотечения"}), [])

    def test_shared_surname_is_not_enough_for_same_person(self):
        self.post_booking(self.slots[0], "Тест Гонка")
        response = self.post_booking(self.slots[1], "Тест Худший", same=True)
        self.assertEqual(response.json()["code"], ["phone_verify"])

    def test_staff_card_is_separate_for_each_person(self):
        self.post_booking(self.slots[0], "Aru Test")
        self.post_booking(self.slots[1], "Little Kid", same=False)
        patient = Appointment.objects.first().patient
        member = patient.family.get()
        self.staff_login()
        own = self.client.get(f"/api/staff/patients/{patient.id}/").json()
        kid = self.client.get(f"/api/staff/patients/{patient.id}/?member={member.id}").json()
        self.assertEqual(len(own["visits"]), 1)
        self.assertEqual(len(kid["visits"]), 1)
        self.assertEqual(kid["profile"]["full_name"], "Little Kid")
        self.assertEqual(kid["profile"]["contact_name"], "Aru Test")

    def test_no_slots_on_holidays_and_done_can_be_undone(self):
        from datetime import date

        from apps.clinics.holidays import is_holiday

        self.assertTrue(is_holiday(date(2027, 1, 1)))
        self.assertFalse(is_holiday(date(2027, 1, 4)))
        self.slots[0].start = timezone.now() + timedelta(minutes=1)
        self.slots[0].end = self.slots[0].start + timedelta(minutes=15)
        self.slots[0].save()
        self.post_booking(self.slots[0], "First Patient", phone="+77010000001")
        item = Appointment.objects.get()
        self.staff_login()
        patch = lambda body: self.client.patch(f"/api/staff/appointments/{item.id}/", body, format="json")
        patch({"status": "in_progress"})
        self.assertEqual(patch({"status": "completed", "final_price": 5000}).status_code, 200)
        undone = patch({"status": "in_progress"})
        self.assertEqual(undone.status_code, 200)
        item.refresh_from_db()
        self.assertIsNone(item.final_price)


class StaffLaterBookingTests(BaseTest):
    def test_staff_books_another_day_and_patient_rules_apply(self):
        user = User.objects.create_user("reception", password="x", is_staff=True)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=user).key)
        body = {"doctor": self.doctor.id, "full_name": "Aru Test", "phone": "+77015550001", "slot_id": self.slots[0].id}
        first = self.client.post("/api/staff/walk-in/", body, format="json")
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["status"], "booked")
        again = self.client.post("/api/staff/walk-in/", {**body, "slot_id": self.slots[1].id}, format="json")
        self.assertEqual(again.status_code, 400)
        taken = self.client.post("/api/staff/walk-in/", {**body, "phone": "+77015550002", "full_name": "Other Man"}, format="json")
        self.assertEqual(taken.status_code, 400)

    def test_export_visits_csv(self):
        user = User.objects.create_user("reception", password="x", is_staff=True)
        self.client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.create(user=user).key)
        self.client.post("/api/staff/walk-in/", {"doctor": self.doctor.id, "full_name": "Aru Test", "phone": "+77015550001", "slot_id": self.slots[0].id}, format="json")
        day = timezone.localtime(self.slots[0].start).date().isoformat()
        response = self.client.get(f"/api/staff/visits/export/?date_from={day}&date_to={day}")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Aru Test", response.content.decode("utf-8-sig"))
