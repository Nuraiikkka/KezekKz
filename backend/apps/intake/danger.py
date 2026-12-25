import re

PATTERNS = {
    "chest_pain": [
        r"давит\w* (в|на) груд", r"груд\w* (давит|жмет|жмёт|сдавл|болит|жжет|жжёт)", r"боль\w* (в|за) груд",
        r"сердц\w*.{0,15}(болит|давит|сжима|колет)", r"(болит|давит|сжимает|колет).{0,10}сердц", r"инфаркт",
        r"кеуде\w*.{0,15}(қыс|ауыр|ауру|сыздай|басад)", r"жүре\w*.{0,15}(қыс|ауыр|ауру|сыздай)", r"кеуде\w*.{0,15}(тас|керу)",
        r"chest.{0,12}(pain|pressure|tight|hurts|crush)", r"(pain|pressure|tightness) in (my |the )?chest",
        r"heart attack",
    ],
    "difficulty_breathing": [
        r"не могу дышать", r"трудно дышать", r"тяжело дышать", r"задыха", r"нечем дышать", r"удуш",
        r"тыныс ала алмай", r"тыныс алу.{0,10}қиын", r"тұншық", r"ентік", r"дем ал\w* алмай", r"дем алу\w*.{0,10}қиын",
        r"дем\w* (жетпей|тарыл|тар)", r"тынысым (тарыл|жетпей|бітіп)", r"ауа жетпей",
        r"can'?t breathe", r"cannot breathe", r"short(ness)? of breath", r"difficulty breathing",
        r"hard to breathe", r"struggling to breathe", r"choking",
    ],
    "severe_bleeding": [
        r"сильн\w* кровотеч", r"кровь не останавлива", r"много крови", r"кровотечение не",
        r"қан кет", r"қан тоқтамай", r"көп қан",
        r"heavy bleeding", r"bleeding (heavily|a lot|badly)", r"won'?t stop bleeding", r"bleeding won'?t stop", r"lots? of blood",
    ],
    "neuro_emergency": [
        r"немее\w*.{0,20}(рук|ног|лиц|половин)", r"онемел\w*.{0,20}(рук|ног|лиц|половин)", r"перекосил\w* лиц",
        r"не могу говорить", r"речь (наруш|путает|невнятн)", r"инсульт", r"парализ",
        r"(қол|аяқ|бет)\w*.{0,15}(ұйып|ұйиды|ұйыс|жансыз|қозғалмай|қисай)", r"инсульт", r"сөйлей алмай",
        r"numb\w*.{0,15}(arm|face|leg|hand|side)", r"(arm|face|leg|hand).{0,15}numb", r"face droop", r"slurred speech",
        r"\bstroke\b", r"paraly",
    ],
    "unconscious": [
        r"теря\w* сознани", r"потерял\w* сознани", r"без сознани", r"обморок", r"судорог", r"не прихожу в себя",
        r"есінен тан", r"талып", r"ессіз", r"құрысу",
        r"\bfaint", r"pass(ed)? out", r"unconscious", r"seizure", r"convuls",
    ],
}

NEGATIONS = ("нет", "без", "не было", "no ", "not ", "without", "жоқ", "емес", "no\n")
TEXT_KEYS = ("reason_text", "symptoms_text", "conditions_text")


def danger_flags(answers):
    text = " ".join(str(answers.get(key, "")) for key in TEXT_KEYS).lower().replace("ё", "е")
    found = []
    for flag, patterns in PATTERNS.items():
        for pattern in patterns:
            for match in re.finditer(pattern.replace("ё", "е"), text):
                before = text[max(0, match.start() - 14):match.start()]
                if any(word in before for word in NEGATIONS):
                    continue
                if flag not in found:
                    found.append(flag)
                break
    return found
