import os
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.clinics.models import Clinic, Doctor, Specialty, StaffProfile
from apps.clinics.schedule import ensure_slots
from apps.clinics.templates import SPECIALTY_TEMPLATES

OLD_NAMES = {
    "Айгерим Нурлановна": "Dr. Aigerim Nurlanovna",
    "Ерлан Беков": "Dr. Yerlan Bekov",
    "Дана Серикова": "Dr. Dana Serikova",
    "Аскар Тулегенов": "Dr. Askar Tulegenov",
    "Мадина Оспанова": "Dr. Madina Ospanova",
    "Нурлан Сейткали": "Dr. Nurlan Seitkali",
    "Алия Мухаметова": "Dr. Aliya Mukhametova",
    "Тимур Абенов": "Dr. Timur Abenov",
    "Сауле Каримова": "Dr. Saule Karimova",
    "Гульнара Жунусова": "Dr. Gulnara Zhunusova",
    "Бахыт Исмаилов": "Dr. Bakhyt Ismailov",
    "Зарина Касымова": "Dr. Zarina Kassymova",
    "Руслан Омаров": "Dr. Ruslan Omarov",
    "Кайрат Досмаилов": "Dr. Kairat Dosmailov",
}

DOCTORS = [
    ("general_practitioner", "Айгерим Нурлановна", "101"),
    ("general_practitioner", "Ерлан Беков", "102"),
    ("pediatrician", "Дана Серикова", "201"),
    ("cardiologist", "Аскар Тулегенов", "301"),
    ("dermatologist", "Мадина Оспанова", "302"),
    ("proctologist", "Нурлан Сейткали", "303"),
    ("neurologist", "Алия Мухаметова", "304"),
    ("ent", "Тимур Абенов", "305"),
    ("ophthalmologist", "Сауле Каримова", "306"),
    ("gynecologist", "Гульнара Жунусова", "401"),
    ("urologist", "Бахыт Исмаилов", "402"),
    ("endocrinologist", "Зарина Касымова", "403"),
    ("gastroenterologist", "Руслан Омаров", "404"),
    ("orthopedist", "Кайрат Досмаилов", "405"),
]


class Command(BaseCommand):
    help = "Add demo clinic, doctors and free slots (only on an empty database), keep slots topped up, keep the staff user"

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Create the demo clinic even if clinics already exist")

    def handle(self, *args, **options):
        if options["force"] or not Clinic.objects.exists():
            self.create_demo()

        for doctor in Doctor.objects.filter(is_active=True).select_related("specialty", "clinic"):
            ensure_slots(doctor)

        password = os.getenv("STAFF_PASSWORD") or "kezek-staff-2026"
        user, created = User.objects.get_or_create(username="reception", defaults={"is_staff": True})
        user.is_staff = True
        user.is_active = True
        user.set_password(password)
        user.save()
        StaffProfile.objects.get_or_create(user=user, defaults={"role": "admin", "full_name": "Reception"})

        self.stdout.write(self.style.SUCCESS("Demo data is ready"))

    def create_demo(self):
        clinic, _ = Clinic.objects.get_or_create(
            slug="pilot-clinic",
            defaults={
                "name": "Клиника «Кезек»",
                "address": "Алматы, пр. Абая, 10",
                "phone": "+7 727 123 45 67",
                "hours": "Пн–Сб 09:00–18:00, перерыв 13:00–14:00",
                "map_url": "https://2gis.kz/almaty/search/Абая 10",
            },
        )
        for code, name, minutes, price in SPECIALTY_TEMPLATES:
            Specialty.objects.get_or_create(
                clinic=clinic, code=code, defaults={"name": name, "visit_minutes": minutes, "price": price}
            )
        for code, full_name, room in DOCTORS:
            specialty = Specialty.objects.get(clinic=clinic, code=code)
            Doctor.objects.filter(clinic=clinic, full_name=OLD_NAMES[full_name]).update(full_name=full_name)
            Doctor.objects.get_or_create(
                clinic=clinic, full_name=full_name, defaults={"specialty": specialty, "room": room}
            )
