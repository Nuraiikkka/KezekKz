import re

from rest_framework import serializers

from apps.clinics.lang import current_lang

WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
SHORT_SURNAMES = {"ю", "и", "о", "э"}

TEXTS = {
    "ru": "Укажите имя и фамилию полностью, без точек, цифр и сокращений.",
    "kk": "Аты-жөніңізді толық жазыңыз: нүктесіз, сандарсыз, қысқартусыз.",
    "en": "Enter the first and last name in full, without dots, digits or initials.",
}


def check_person_name(value):
    value = " ".join((value or "").split())
    words = value.split(" ")
    ok = len(words) >= 2 and all(WORD.fullmatch(word) for word in words)
    if ok:
        for index, word in enumerate(words):
            letters = sum(char.isalpha() for char in word)
            allowed_short = len(words) == 2 and index == 1 and word.lower() in SHORT_SURNAMES
            if letters < 2 and not allowed_short:
                ok = False
    if not ok:
        raise serializers.ValidationError(TEXTS[current_lang()])
    return value
