from django.test import TestCase

from apps.clinics.demo_translations import clinic_translations, doctor_translations
from apps.clinics.models import Clinic, Doctor, Specialty


class TranslationTests(TestCase):
    def setUp(self):
        self.clinic = Clinic.objects.create(
            name="Клиника «Кезек»", slug="c1", address="Алматы", hours="Пн–Сб", translations=clinic_translations()
        )
        specialty = Specialty.objects.create(clinic=self.clinic, code="general_practitioner", name="General practitioner")
        Doctor.objects.create(
            clinic=self.clinic, specialty=specialty, full_name="Ерлан Беков", room="1", translations=doctor_translations("Ерлан Беков")
        )

    def test_default_is_russian(self):
        data = self.client.get("/api/clinics/").json()
        self.assertEqual(data[0]["name"], "Клиника «Кезек»")

    def test_english_header(self):
        data = self.client.get("/api/clinics/", HTTP_ACCEPT_LANGUAGE="en").json()
        self.assertEqual(data[0]["name"], "Kezek Clinic")
        doctors = self.client.get("/api/clinics/c1/doctors/", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9").json()
        self.assertEqual(doctors[0]["full_name"], "Yerlan Bekov")

    def test_kazakh_query_param(self):
        data = self.client.get("/api/clinics/?lang=kk").json()
        self.assertEqual(data[0]["name"], "«Кезек» клиникасы")

    def test_missing_translation_falls_back(self):
        self.clinic.translations = {"en": {"name": "Only name"}}
        self.clinic.save()
        data = self.client.get("/api/clinics/", HTTP_ACCEPT_LANGUAGE="en").json()
        self.assertEqual(data[0]["name"], "Only name")
        self.assertEqual(data[0]["address"], "Алматы")

    def test_unknown_language_is_russian(self):
        data = self.client.get("/api/clinics/", HTTP_ACCEPT_LANGUAGE="fr").json()
        self.assertEqual(data[0]["name"], "Клиника «Кезек»")
