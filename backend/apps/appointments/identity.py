from apps.clinics.lang import current_lang

from .models import Patient

TEXTS = {
    "phone_taken": {
        "ru": "Этот номер уже есть в клинике. Это тот же человек?",
        "kk": "Бұл нөмір клиникада бар. Бұл сол адам ба?",
        "en": "This phone number is already in the clinic. Is this the same person?",
    },
    "phone_verify": {
        "ru": "Имя не совпадает с владельцем номера. Если вы записываете другого человека (ребёнка, родителя), выберите «Это другой человек». Если это ваш номер, войдите в профиль по PIN или через Telegram.",
        "kk": "Аты нөмір иесімен сәйкес келмейді. Басқа адамды (бала, ата-ана) жазсаңыз, «Бұл басқа адам» таңдаңыз. Нөмір сіздікі болса, PIN немесе Telegram арқылы кіріңіз.",
        "en": "The name does not match the owner of this number. If you are booking someone else (a child, a parent), choose \"This is another person\". If the number is yours, log in with your PIN or Telegram.",
    },
}


def normalized(name):
    return " ".join(name.casefold().replace("ё", "е").split())


def names_match(first, second):
    return normalized(first) == normalized(second)


def names_overlap(first, second):
    one, two = normalized(first).split(), normalized(second).split()
    if not one or not two:
        return False
    shorter, longer = (one, two) if len(one) <= len(two) else (two, one)
    if len(shorter) == 1:
        return any(word.startswith(shorter[0]) or shorter[0].startswith(word) for word in longer)
    used = set()
    for word in shorter:
        hit = next((i for i, other in enumerate(longer) if i not in used and (other.startswith(word) or word.startswith(other))), None)
        if hit is None:
            return False
        used.add(hit)
    return True


def mask_name(name):
    parts = []
    for word in name.split():
        parts.append(word[:2] + "***" if len(word) > 2 else word[:1] + "***")
    return " ".join(parts)


def is_owner(patient, owner_token):
    return bool(owner_token and patient.api_token and owner_token == patient.api_token)


def phone_conflict(phone, name, same_person, owner_token="", staff=False):
    """Returns (error_dict, mode). mode is None, 'same' or 'other'."""
    existing = Patient.objects.filter(phone=phone).first()
    if existing is None or names_match(existing.full_name, name):
        return None, None
    if is_owner(existing, owner_token):
        return None, "other" if same_person is False else None
    lang = current_lang()
    shown = existing.full_name if staff else mask_name(existing.full_name)
    if same_person is None:
        return {"phone": [TEXTS["phone_taken"][lang]], "code": ["phone_taken"], "masked_name": [shown]}, None
    if same_person is False:
        return None, "other"
    if staff or names_overlap(existing.full_name, name):
        return None, "same"
    return {"phone": [TEXTS["phone_verify"][lang]], "code": ["phone_verify"], "masked_name": [shown]}, None
