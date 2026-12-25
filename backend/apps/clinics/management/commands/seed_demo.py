import os
from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.clinics.demo_schedules import DEMO_SCHEDULES, expand
from apps.clinics.demo_translations import HOURS_RU, clinic_translations, doctor_translations
from apps.clinics.models import Clinic, Doctor, DoctorDay, Specialty, StaffProfile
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

        first_doctor = Doctor.objects.filter(is_active=True).order_by("id").first()
        if first_doctor is not None:
            doc_user, _ = User.objects.get_or_create(username="doctor", defaults={"is_staff": True})
            doc_user.is_staff = True
            doc_user.is_active = True
            if not doc_user.has_usable_password() or not StaffProfile.objects.filter(user=doc_user).exists():
                doc_user.set_password(password)
            doc_user.save()
            profile, _ = StaffProfile.objects.get_or_create(user=doc_user, defaults={"role": "doctor"})
            if profile.role == "doctor" and profile.doctor_id is None:
                profile.doctor = first_doctor
                profile.full_name = first_doctor.full_name
                profile.save()

        self.stdout.write(self.style.SUCCESS("Demo data is ready"))

    def create_demo(self):
        clinic, _ = Clinic.objects.get_or_create(
            slug="pilot-clinic",
            defaults={
                "name": "Клиника «Кезек»",
                "address": "Алматы, пр. Абая, 10",
                "phone": "+7 727 123 45 67",
                "hours": HOURS_RU,
                "map_url": "https://2gis.kz/almaty/search/Абая 10",
                "translations": clinic_translations(),
            },
        )
        for code, name, minutes, price in SPECIALTY_TEMPLATES:
            Specialty.objects.get_or_create(
                clinic=clinic, code=code, defaults={"name": name, "visit_minutes": minutes, "price": price}
            )
        for code, full_name, room in DOCTORS:
            specialty = Specialty.objects.get(clinic=clinic, code=code)
            Doctor.objects.filter(clinic=clinic, full_name=OLD_NAMES[full_name]).update(full_name=full_name)
            doctor, created = Doctor.objects.get_or_create(
                clinic=clinic, full_name=full_name, defaults={"specialty": specialty, "room": room, "translations": doctor_translations(full_name)}
            )
            if created and full_name in DEMO_SCHEDULES:
                rows = expand(DEMO_SCHEDULES[full_name])
                first = rows[0]
                doctor.work_start, doctor.work_end = datetime.strptime(first[1], "%H:%M").time(), datetime.strptime(first[2], "%H:%M").time()
                doctor.break_start = datetime.strptime(first[3], "%H:%M").time() if first[3] else None
                doctor.break_end = datetime.strptime(first[4], "%H:%M").time() if first[4] else None
                doctor.work_days = ",".join(str(r[0]) for r in rows)
                doctor.save()
                for day, start, end, b_start, b_end in rows:
                    DoctorDay.objects.update_or_create(
                        doctor=doctor,
                        weekday=day,
                        defaults={
                            "start_time": datetime.strptime(start, "%H:%M").time(),
                            "end_time": datetime.strptime(end, "%H:%M").time(),
                            "break_start": datetime.strptime(b_start, "%H:%M").time() if b_start else None,
                            "break_end": datetime.strptime(b_end, "%H:%M").time() if b_end else None,
                        },
                    )
