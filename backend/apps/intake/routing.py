from .danger import danger_flags

RED_FLAGS = ["difficulty_breathing", "chest_pain", "severe_bleeding", "neuro_emergency", "unconscious", "anaphylaxis", "swallowed_object", "crisis"]


def all_red_flags(answers):
    flags = list(answers.get("red_flags", []))
    for flag in danger_flags(answers):
        if flag not in flags:
            flags.append(flag)
    return flags

REASON_TO_SPECIALTY = {
    "fever_cold": "general_practitioner",
    "injury": "general_practitioner",
    "chronic_followup": "general_practitioner",
    "general_checkup": "general_practitioner",
    "other": "general_practitioner",
}


def get_urgency(answers):
    red_flags = all_red_flags(answers)
    pain = answers.get("pain_level", 1)

    reasons = []
    for flag in red_flags:
        if flag in RED_FLAGS:
            reasons.append("Red flag symptom: " + flag.replace("_", " "))
    if reasons:
        return "urgent", reasons

    if "high_fever" in red_flags:
        reasons.append("High fever")
    if pain >= 4:
        reasons.append("Strong pain")
    if answers.get("age_group") == "senior" and pain >= 3:
        reasons.append("Age 65 or older with pain")
    if reasons:
        return "priority", reasons

    return "routine", ["No red flag symptoms"]


def get_specialty(answers, codes):
    if answers.get("age_group") == "child" and "pediatrician" in codes:
        return "pediatrician"
    if "chest_pain" in all_red_flags(answers) and "cardiologist" in codes:
        return "cardiologist"

    preferred = answers.get("preferred_specialty")
    if preferred == "pediatrician" and answers.get("age_group") in ("adult", "senior") and "general_practitioner" in codes:
        return "general_practitioner"
    if preferred in codes:
        return preferred

    if answers.get("age_group") == "child" and "pediatrician" in codes:
        return "pediatrician"

    by_reason = REASON_TO_SPECIALTY.get(answers.get("reason"))
    if by_reason in codes:
        return by_reason

    if "general_practitioner" in codes:
        return "general_practitioner"
    return codes[0]


def need_emergency(answers):
    red_flags = all_red_flags(answers)
    return any(flag in RED_FLAGS for flag in red_flags)
