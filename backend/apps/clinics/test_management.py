import base64
from datetime import time, timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from apps.appointments.models import Appointment, Patient

from .models import Clinic, Doctor, Specialty, StaffProfile, TimeSlot

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 200).decode()


class ManagementBase(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user("boss", password="pass12345", is_staff=True)
        StaffProfile.objects.create(user=self.admin, role="admin")
        self.registrar = User.objects.create_user("desk", password="pass12345", is_staff=True)
        StaffProfile.objects.create(user=self.registrar, role="registrar")
        self.clinic = Clinic.objects.create(name="Test Clinic", slug="test")
        self.specialty = Specialty.objects.create(clinic=self.clinic, code="gp", name="GP", visit_minutes=30)

    def login(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def new_doctor(self, **extra):
        data = {"clinic": self.clinic.id, "specialty": self.specialty.id, "full_name": "Айгерим Тест", "room": "5", **extra}
        return self.client.post("/api/staff/manage/doctors/", data, format="json")


class RolesTests(ManagementBase):
    def test_login_returns_the_role(self):
        result = self.client.post("/api/auth/token/", {"username": "desk", "password": "pass12345"}, format="json")
        self.assertEqual(result.data["role"], "registrar")
        result = self.client.post("/api/auth/token/", {"username": "boss", "password": "pass12345"}, format="json")
        self.assertEqual(result.data["role"], "admin")

    def test_registrar_cannot_manage_the_clinic(self):
        self.login(self.registrar)
        self.assertEqual(self.client.get("/api/staff/manage/doctors/").status_code, 403)
        self.assertEqual(self.client.post("/api/staff/manage/clinics/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/staff/manage/accounts/").status_code, 403)

    def test_registrar_cannot_see_analytics(self):
        self.login(self.registrar)
        self.assertEqual(self.client.get("/api/staff/stats/").status_code, 403)

    def test_registrar_can_work_with_the_queue(self):
        self.login(self.registrar)
        doctor = Doctor.objects.create(clinic=self.clinic, specialty=self.specialty, full_name="Dr", room="1")
        self.assertEqual(self.client.get(f"/api/staff/queue/?doctor={doctor.id}").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/staff/doctors/{doctor.id}/", {"delay_minutes": 5}, format="json").status_code, 200)

    def test_nobody_without_login(self):
        self.assertEqual(self.client.get("/api/staff/manage/doctors/").status_code, 401)
        self.assertEqual(self.client.get("/api/staff/me/").status_code, 401)

    def test_old_staff_without_profile_is_an_admin(self):
        old = User.objects.create_user("old", password="pass12345", is_staff=True)
        self.login(old)
        self.assertEqual(self.client.get("/api/staff/me/").data["role"], "admin")


class ClinicTests(ManagementBase):
    def test_add_a_clinic_with_a_slug_from_the_name(self):
        self.login(self.admin)
        result = self.client.post("/api/staff/manage/clinics/", {"name": "Клиника Нур", "address": "Астана", "phone": "+7 700 000 00 00"}, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["slug"], "klinika-nur")
        again = self.client.post("/api/staff/manage/clinics/", {"name": "Клиника Нур"}, format="json")
        self.assertEqual(again.data["slug"], "klinika-nur-2")

    def test_hidden_clinic_is_not_public(self):
        self.login(self.admin)
        self.client.patch(f"/api/staff/manage/clinics/{self.clinic.id}/", {"is_active": False}, format="json")
        self.client.credentials()
        self.assertEqual(self.client.get("/api/clinics/").data, [])
        self.assertEqual(self.client.get("/api/clinics/test/specialties/").status_code, 404)
        self.assertEqual(self.client.get("/api/intake/questions/?clinic=test").status_code, 404)

    def test_cannot_delete_a_clinic_with_doctors(self):
        self.login(self.admin)
        Doctor.objects.create(clinic=self.clinic, specialty=self.specialty, full_name="Dr", room="1")
        self.assertEqual(self.client.delete(f"/api/staff/manage/clinics/{self.clinic.id}/").status_code, 400)

    def test_empty_clinic_can_be_deleted(self):
        self.login(self.admin)
        empty = Clinic.objects.create(name="Empty", slug="empty")
        self.assertEqual(self.client.delete(f"/api/staff/manage/clinics/{empty.id}/").status_code, 204)


class SpecialtyTests(ManagementBase):
    def test_add_a_custom_specialty(self):
        self.login(self.admin)
        result = self.client.post("/api/staff/manage/specialties/", {"clinic": self.clinic.id, "name": "Логопед", "visit_minutes": 40, "price": 9000}, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertTrue(result.data["code"])

    def test_wrong_price_and_time(self):
        self.login(self.admin)
        base = {"clinic": self.clinic.id, "name": "X"}
        self.assertEqual(self.client.post("/api/staff/manage/specialties/", {**base, "visit_minutes": 2, "price": 1}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/staff/manage/specialties/", {**base, "visit_minutes": 20, "price": -5}, format="json").status_code, 400)

    def test_templates_list(self):
        self.login(self.admin)
        self.assertEqual(len(self.client.get("/api/staff/manage/specialty-templates/").data), 13)

    def test_hidden_specialty_is_not_in_the_questionnaire(self):
        self.login(self.admin)
        self.client.patch(f"/api/staff/manage/specialties/{self.specialty.id}/", {"is_active": False}, format="json")
        self.client.credentials()
        options = [o["value"] for o in self.client.get("/api/intake/questions/?clinic=test").data[1]["options"]]
        self.assertNotIn("gp", options)


class DoctorTests(ManagementBase):
    def test_new_doctor_gets_slots_on_the_schedule(self):
        self.login(self.admin)
        result = self.new_doctor(work_start="09:00", work_end="12:00", break_start=None, break_end=None, work_days=[0, 1, 2, 3, 4, 5, 6])
        self.assertEqual(result.status_code, 201)
        doctor = Doctor.objects.get(id=result.data["id"])
        slots = doctor.slots.all()
        self.assertTrue(slots.exists())
        for slot in slots:
            local = timezone.localtime(slot.start)
            self.assertTrue(time(9, 0) <= local.time() < time(12, 0))
            self.assertEqual(int((slot.end - slot.start).total_seconds() // 60), 30)

    def test_lunch_break_has_no_slots(self):
        self.login(self.admin)
        result = self.new_doctor(work_start="09:00", work_end="18:00", break_start="13:00", break_end="14:00", work_days=[0, 1, 2, 3, 4, 5, 6])
        doctor = Doctor.objects.get(id=result.data["id"])
        hours = {timezone.localtime(s.start).hour for s in doctor.slots.all()}
        self.assertNotIn(13, hours)

    def test_only_working_days(self):
        self.login(self.admin)
        result = self.new_doctor(work_days=[0])
        doctor = Doctor.objects.get(id=result.data["id"])
        days = {timezone.localtime(s.start).weekday() for s in doctor.slots.all()}
        self.assertEqual(days, {0})

    def test_wrong_schedule(self):
        self.login(self.admin)
        self.assertEqual(self.new_doctor(work_start="18:00", work_end="09:00").status_code, 400)
        self.assertEqual(self.new_doctor(break_start="08:00", break_end="09:30").status_code, 400)
        self.assertEqual(self.new_doctor(work_days=[]).status_code, 400)
        self.assertEqual(self.new_doctor(full_name=" ").status_code, 400)

    def test_specialty_of_another_clinic_is_rejected(self):
        self.login(self.admin)
        other = Clinic.objects.create(name="Other", slug="other")
        foreign = Specialty.objects.create(clinic=other, code="x", name="X")
        result = self.client.post("/api/staff/manage/doctors/", {"clinic": self.clinic.id, "specialty": foreign.id, "full_name": "Dr Foreign"}, format="json")
        self.assertEqual(result.status_code, 400)

    def test_changing_the_schedule_rebuilds_free_slots(self):
        self.login(self.admin)
        result = self.new_doctor(work_days=[0, 1, 2, 3, 4, 5, 6])
        doctor = Doctor.objects.get(id=result.data["id"])
        self.client.patch(f"/api/staff/manage/doctors/{doctor.id}/", {"work_start": "10:00", "work_end": "11:00", "break_start": None, "break_end": None}, format="json")
        starts = {timezone.localtime(s.start).time() for s in doctor.slots.filter(start__gt=timezone.now())}
        self.assertTrue(starts <= {time(10, 0), time(10, 30)})

    def test_hidden_doctor_has_no_public_slots_and_cannot_be_booked(self):
        self.login(self.admin)
        doctor = Doctor.objects.get(id=self.new_doctor(work_days=[0, 1, 2, 3, 4, 5, 6]).data["id"])
        slot = doctor.slots.filter(start__gt=timezone.now()).first()
        self.client.patch(f"/api/staff/manage/doctors/{doctor.id}/", {"is_active": False}, format="json")
        self.client.credentials()
        self.assertEqual(self.client.get("/api/clinics/test/slots/?specialty=gp").data, [])
        self.assertEqual(self.client.get("/api/clinics/test/doctors/").data, [])
        self.assertTrue(slot is not None)

    def test_doctor_with_visits_cannot_be_deleted(self):
        self.login(self.admin)
        doctor = Doctor.objects.get(id=self.new_doctor(work_days=[0, 1, 2, 3, 4, 5, 6]).data["id"])
        slot = doctor.slots.first()
        patient = Patient.objects.create(full_name="P", phone="+77000000001")
        Appointment.objects.create(patient=patient, doctor=doctor, slot=slot, urgency="routine", queue_number=1)
        self.assertEqual(self.client.delete(f"/api/staff/manage/doctors/{doctor.id}/").status_code, 400)

    def test_doctor_without_visits_can_be_deleted(self):
        self.login(self.admin)
        doctor = Doctor.objects.get(id=self.new_doctor().data["id"])
        self.assertEqual(self.client.delete(f"/api/staff/manage/doctors/{doctor.id}/").status_code, 204)


class PhotoTests(ManagementBase):
    def doctor(self):
        return Doctor.objects.create(clinic=self.clinic, specialty=self.specialty, full_name="Dr Photo", room="1")

    def test_upload_and_show_a_photo(self):
        self.login(self.admin)
        doctor = self.doctor()
        result = self.client.post(f"/api/staff/manage/doctors/{doctor.id}/photo/", {"image": f"data:image/png;base64,{PNG}"}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertIn(f"/api/doctors/{doctor.id}/photo/", result.data["photo_url"])
        self.client.credentials()
        picture = self.client.get(f"/api/doctors/{doctor.id}/photo/")
        self.assertEqual(picture.status_code, 200)
        self.assertEqual(picture["Content-Type"], "image/png")

    def test_wrong_files_are_rejected(self):
        self.login(self.admin)
        doctor = self.doctor()
        url = f"/api/staff/manage/doctors/{doctor.id}/photo/"
        self.assertEqual(self.client.post(url, {"image": "hello"}, format="json").status_code, 400)
        fake = base64.b64encode(b"not a picture at all").decode()
        self.assertEqual(self.client.post(url, {"image": f"data:image/png;base64,{fake}"}, format="json").status_code, 400)
        big = base64.b64encode(b"\x89PNG" + b"0" * 500_000).decode()
        self.assertEqual(self.client.post(url, {"image": f"data:image/png;base64,{big}"}, format="json").status_code, 400)

    def test_registrar_cannot_upload(self):
        self.login(self.registrar)
        doctor = self.doctor()
        result = self.client.post(f"/api/staff/manage/doctors/{doctor.id}/photo/", {"image": f"data:image/png;base64,{PNG}"}, format="json")
        self.assertEqual(result.status_code, 403)

    def test_remove_a_photo(self):
        self.login(self.admin)
        doctor = self.doctor()
        self.client.post(f"/api/staff/manage/doctors/{doctor.id}/photo/", {"image": f"data:image/png;base64,{PNG}"}, format="json")
        self.client.delete(f"/api/staff/manage/doctors/{doctor.id}/photo/")
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/doctors/{doctor.id}/photo/").status_code, 404)


class TimeOffTests(ManagementBase):
    def setUp(self):
        super().setUp()
        self.login(self.admin)
        self.doctor = Doctor.objects.get(id=self.new_doctor(work_days=[0, 1, 2, 3, 4, 5, 6], break_start=None, break_end=None).data["id"])
        self.day = timezone.localdate() + timedelta(days=3)

    def slots_on(self, day):
        return [s for s in self.doctor.slots.all() if timezone.localtime(s.start).date() == day]

    def test_vacation_removes_free_slots(self):
        self.assertTrue(self.slots_on(self.day))
        result = self.client.post(f"/api/staff/manage/doctors/{self.doctor.id}/time-off/", {"date_from": self.day.isoformat(), "date_to": self.day.isoformat(), "reason": "Vacation"}, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertGreater(result.data["free_slots_removed"], 0)
        self.assertEqual(self.slots_on(self.day), [])

    def test_a_break_on_one_day_removes_only_those_hours(self):
        self.client.post(f"/api/staff/manage/doctors/{self.doctor.id}/time-off/", {"date_from": self.day.isoformat(), "date_to": self.day.isoformat(), "start_time": "12:00", "end_time": "13:00"}, format="json")
        hours = {timezone.localtime(s.start).hour for s in self.slots_on(self.day)}
        self.assertNotIn(12, hours)
        self.assertIn(11, hours)

    def test_booked_slots_are_kept_and_counted(self):
        slot = self.slots_on(self.day)[0]
        patient = Patient.objects.create(full_name="P", phone="+77000000002")
        Appointment.objects.create(patient=patient, doctor=self.doctor, slot=slot, urgency="routine", queue_number=1)
        slot.is_booked = True
        slot.save()
        result = self.client.post(f"/api/staff/manage/doctors/{self.doctor.id}/time-off/", {"date_from": self.day.isoformat(), "date_to": self.day.isoformat()}, format="json")
        self.assertEqual(result.data["booked_visits_in_range"], 1)
        self.assertTrue(TimeSlot.objects.filter(id=slot.id).exists())

    def test_wrong_dates_and_times(self):
        url = f"/api/staff/manage/doctors/{self.doctor.id}/time-off/"
        before = (self.day - timedelta(days=2)).isoformat()
        self.assertEqual(self.client.post(url, {"date_from": self.day.isoformat(), "date_to": before}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"date_from": self.day.isoformat(), "date_to": self.day.isoformat(), "start_time": "10:00"}, format="json").status_code, 400)
        self.assertEqual(self.client.post(url, {"date_from": self.day.isoformat(), "date_to": self.day.isoformat(), "start_time": "12:00", "end_time": "11:00"}, format="json").status_code, 400)

    def test_removing_time_off_brings_slots_back(self):
        created = self.client.post(f"/api/staff/manage/doctors/{self.doctor.id}/time-off/", {"date_from": self.day.isoformat(), "date_to": self.day.isoformat()}, format="json")
        self.client.delete(f"/api/staff/manage/time-off/{created.data['id']}/")
        self.assertTrue(self.slots_on(self.day))


class AccountTests(ManagementBase):
    def test_admin_creates_a_registrar(self):
        self.login(self.admin)
        result = self.client.post("/api/staff/manage/accounts/", {"username": "nurse2", "password": "longpass123", "role": "registrar", "full_name": "Nurse"}, format="json")
        self.assertEqual(result.status_code, 201)
        login = self.client.post("/api/auth/token/", {"username": "nurse2", "password": "longpass123"}, format="json")
        self.assertEqual(login.data["role"], "registrar")

    def test_short_password_and_duplicate_name(self):
        self.login(self.admin)
        self.assertEqual(self.client.post("/api/staff/manage/accounts/", {"username": "a1", "password": "short", "role": "registrar"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/staff/manage/accounts/", {"username": "BOSS", "password": "longpass123", "role": "registrar"}, format="json").status_code, 400)

    def test_last_admin_cannot_be_removed_or_demoted(self):
        self.login(self.admin)
        self.assertEqual(self.client.patch(f"/api/staff/manage/accounts/{self.admin.id}/", {"role": "registrar"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/staff/manage/accounts/{self.admin.id}/", {"is_active": False}, format="json").status_code, 400)
        self.assertEqual(self.client.delete(f"/api/staff/manage/accounts/{self.admin.id}/").status_code, 400)

    def test_admin_can_demote_when_there_is_another_admin(self):
        second = User.objects.create_user("boss2", password="pass12345", is_staff=True)
        StaffProfile.objects.create(user=second, role="admin")
        self.login(self.admin)
        self.assertEqual(self.client.patch(f"/api/staff/manage/accounts/{second.id}/", {"role": "registrar"}, format="json").status_code, 200)

    def test_password_reset_and_deactivation(self):
        self.login(self.admin)
        self.client.patch(f"/api/staff/manage/accounts/{self.registrar.id}/", {"password": "brandnew123"}, format="json")
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/token/", {"username": "desk", "password": "brandnew123"}, format="json").status_code, 200)
        self.login(self.admin)
        self.client.patch(f"/api/staff/manage/accounts/{self.registrar.id}/", {"is_active": False}, format="json")
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/token/", {"username": "desk", "password": "brandnew123"}, format="json").status_code, 400)


class SeedTests(ManagementBase):
    def test_seed_keeps_edits_when_clinics_exist(self):
        self.clinic.name = "My Edited Clinic"
        self.clinic.save()
        call_command("seed_demo")
        self.clinic.refresh_from_db()
        self.assertEqual(self.clinic.name, "My Edited Clinic")
        self.assertFalse(Clinic.objects.filter(slug="pilot-clinic").exists())

    def test_seed_creates_the_demo_on_an_empty_database(self):
        Clinic.objects.all().delete()
        call_command("seed_demo")
        self.assertTrue(Clinic.objects.filter(slug="pilot-clinic").exists())
        self.assertEqual(Doctor.objects.count(), 14)
        self.assertTrue(TimeSlot.objects.exists())

    def test_seed_makes_reception_an_admin(self):
        call_command("seed_demo")
        user = User.objects.get(username="reception")
        self.assertEqual(user.staff_profile.role, "admin")


class PerDayScheduleTests(ManagementBase):
    def make(self, schedule, **extra):
        return self.client.post(
            "/api/staff/manage/doctors/",
            {"clinic": self.clinic.id, "specialty": self.specialty.id, "full_name": "Per Day Doctor", "room": "7", "schedule": schedule, **extra},
            format="json",
        )

    def setUp(self):
        super().setUp()
        self.login(self.admin)

    def test_each_weekday_has_its_own_hours(self):
        schedule = [
            {"weekday": 0, "start_time": "08:00", "end_time": "10:00", "break_start": None, "break_end": None},
            {"weekday": 1, "start_time": "14:00", "end_time": "17:00", "break_start": "15:00", "break_end": "15:30"},
        ]
        result = self.make(schedule)
        self.assertEqual(result.status_code, 201)
        self.assertEqual([d["weekday"] for d in result.data["schedule"]], [0, 1])
        doctor = Doctor.objects.get(id=result.data["id"])
        mondays = {timezone.localtime(s.start).time() for s in doctor.slots.all() if timezone.localtime(s.start).weekday() == 0}
        tuesdays = {timezone.localtime(s.start).time() for s in doctor.slots.all() if timezone.localtime(s.start).weekday() == 1}
        self.assertTrue(mondays <= {time(8, 0), time(8, 30), time(9, 0), time(9, 30)})
        self.assertTrue(tuesdays <= {time(14, 0), time(14, 30), time(15, 30), time(16, 0), time(16, 30)})
        self.assertNotIn(time(15, 0), tuesdays)
        days = {timezone.localtime(s.start).weekday() for s in doctor.slots.all()}
        self.assertEqual(days, {0, 1})

    def test_changing_one_day_rebuilds_the_slots(self):
        base = [{"weekday": d, "start_time": "09:00", "end_time": "12:00", "break_start": None, "break_end": None} for d in range(7)]
        doctor_id = self.make(base).data["id"]
        changed = [dict(x) for x in base]
        changed[2] = {"weekday": 2, "start_time": "15:00", "end_time": "16:00", "break_start": None, "break_end": None}
        self.client.patch(f"/api/staff/manage/doctors/{doctor_id}/", {"schedule": changed}, format="json")
        doctor = Doctor.objects.get(id=doctor_id)
        wednesdays = {timezone.localtime(s.start).time() for s in doctor.slots.filter(start__gt=timezone.now()) if timezone.localtime(s.start).weekday() == 2}
        self.assertTrue(wednesdays <= {time(15, 0), time(15, 30)})

    def test_wrong_days_are_rejected(self):
        ok = {"weekday": 0, "start_time": "09:00", "end_time": "12:00", "break_start": None, "break_end": None}
        self.assertEqual(self.make([]).status_code, 400)
        self.assertEqual(self.make([ok, ok]).status_code, 400)
        self.assertEqual(self.make([{**ok, "end_time": "08:00"}]).status_code, 400)
        self.assertEqual(self.make([{**ok, "break_start": "11:00", "break_end": "13:00"}]).status_code, 400)
        self.assertEqual(self.make([{**ok, "weekday": 9}]).status_code, 400)
        self.assertEqual(self.make([{**ok, "break_start": "10:00", "break_end": None}]).status_code, 400)

    def test_old_style_fields_still_work_and_return_a_schedule(self):
        result = self.new_doctor(work_start="10:00", work_end="12:00", work_days=[1, 3])
        self.assertEqual(result.status_code, 201)
        self.assertEqual([d["weekday"] for d in result.data["schedule"]], [1, 3])
        self.assertEqual(result.data["schedule"][0]["start_time"], "10:00")

    def test_seed_makes_different_hours_for_different_doctors(self):
        Clinic.objects.all().delete()
        call_command("seed_demo")
        aigerim = Doctor.objects.get(full_name="Айгерим Нурлановна")
        bakhyt = Doctor.objects.get(full_name="Бахыт Исмаилов")
        self.assertNotEqual(
            {(d.weekday, d.start_time) for d in aigerim.days.all()}, {(d.weekday, d.start_time) for d in bakhyt.days.all()}
        )
        yerlan = Doctor.objects.get(full_name="Ерлан Беков")
        starts = {d.start_time for d in yerlan.days.all()}
        self.assertEqual(starts, {time(14, 0), time(9, 0)})

    def test_slots_follow_the_per_day_schedule_after_the_daily_refresh(self):
        doctor = Doctor.objects.get(id=self.make([{"weekday": 3, "start_time": "09:00", "end_time": "10:00", "break_start": None, "break_end": None}]).data["id"])
        doctor.slots.all().delete()
        from .schedule import ensure_slots

        ensure_slots(doctor)
        self.assertEqual({timezone.localtime(s.start).weekday() for s in doctor.slots.all()}, {3})
