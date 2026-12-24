HOURS_RU = "Пн–Сб 08:00–20:00, у каждого врача свой график"
OLD_HOURS_RU = "Пн–Сб 09:00–18:00, перерыв 13:00–14:00"

CLINIC = {
    "kk": {"name": "«Кезек» клиникасы", "address": "Алматы, Абай даңғылы, 10", "hours": "Дс–Сб 08:00–20:00, әр дәрігердің өз кестесі бар"},
    "en": {"name": "Kezek Clinic", "address": "10 Abay Ave, Almaty", "hours": "Mon–Sat 08:00–20:00, each doctor has own hours"},
}

DOCTORS = {
    "Айгерим Нурлановна": {"kk": "Әйгерім Нұрланқызы", "en": "Aigerim Nurlanovna"},
    "Ерлан Беков": {"kk": "Ерлан Беков", "en": "Yerlan Bekov"},
    "Дана Серикова": {"kk": "Дана Серікова", "en": "Dana Serikova"},
    "Аскар Тулегенов": {"kk": "Асқар Төлегенов", "en": "Askar Tulegenov"},
    "Мадина Оспанова": {"kk": "Мадина Оспанова", "en": "Madina Ospanova"},
    "Нурлан Сейткали": {"kk": "Нұрлан Сейтқали", "en": "Nurlan Seitkali"},
    "Алия Мухаметова": {"kk": "Әлия Мұхаметова", "en": "Aliya Mukhametova"},
    "Тимур Абенов": {"kk": "Тимур Абенов", "en": "Timur Abenov"},
    "Сауле Каримова": {"kk": "Сәуле Кәрімова", "en": "Saule Karimova"},
    "Гульнара Жунусова": {"kk": "Гүлнар Жүнісова", "en": "Gulnara Zhunusova"},
    "Бахыт Исмаилов": {"kk": "Бақыт Исмаилов", "en": "Bakhyt Ismailov"},
    "Зарина Касымова": {"kk": "Зарина Қасымова", "en": "Zarina Kassymova"},
    "Руслан Омаров": {"kk": "Руслан Омаров", "en": "Ruslan Omarov"},
    "Кайрат Досмаилов": {"kk": "Қайрат Досмаилов", "en": "Kairat Dosmailov"},
}


def clinic_translations():
    return {lang: dict(values) for lang, values in CLINIC.items()}


def doctor_translations(full_name):
    names = DOCTORS.get(full_name)
    if not names:
        return {}
    return {lang: {"full_name": value} for lang, value in names.items()}
