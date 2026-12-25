from apps.clinics.lang import current_lang

from .models import Patient

TEXTS = {
    "phone_taken": {
        "ru": "Этот номер уже зарегистрирован. Это тот же человек?",
        "kk": "Бұл нөмір тіркелген. Бұл сол адам ба?",
        "en": "This phone number is already registered. Is this the same person?",
    },
    "phone_other": {
        "ru": "Номер принадлежит другому человеку. Укажите свой номер телефона.",
        "kk": "Нөмір басқа адамға тиесілі. Өз телефон нөміріңізді енгізіңіз.",
        "en": "This number belongs to someone else. Please enter your own phone number.",
    },
}


def normalized(name):
    return " ".join(name.casefold().replace("ё", "е").split())


def names_match(first, second):
    return normalized(first) == normalized(second)


def mask_name(name):
    parts = []
    for word in name.split():
        parts.append(word[:2] + "***" if len(word) > 2 else word[:1] + "***")
    return " ".join(parts)


def phone_conflict(phone, name, same_person, owner_token=""):
    existing = Patient.objects.filter(phone=phone).first()
    if existing is None or names_match(existing.full_name, name):
        return None
    if owner_token and existing.api_token and owner_token == existing.api_token:
        return None
    lang = current_lang()
    if same_person is None:
        return {"phone": [TEXTS["phone_taken"][lang]], "code": ["phone_taken"], "masked_name": [mask_name(existing.full_name)]}
    if same_person is False:
        return {"phone": [TEXTS["phone_other"][lang]], "code": ["phone_other"]}
    return None


def is_owner(patient, owner_token):
    return bool(owner_token and patient.api_token and owner_token == patient.api_token)
