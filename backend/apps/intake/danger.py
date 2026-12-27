import re

PATTERNS = {
    "anaphylaxis": [
        r"отек\w* (горл|язык|лиц|губ|гортан)", r"(горло|язык|лицо|губы) (опух|распух|отек|отёк)", r"сжима\w* горл", r"анафилакс", r"аллергическ\w* шок",
        r"тамақ\w* іс", r"тіл\w* іс", r"бет\w* іс", r"көмей\w* іс", r"анафилакси",
        r"(throat|tongue|face|lips?) (is |are )?(swell|swollen|closing)", r"swelling of (the |my )?(throat|tongue|face|lips)", r"anaphyla", r"allergic (shock|reaction).{0,25}(breath|throat)",
    ],
    "crisis": [
        r"не хочу жить", r"жить не хочу", r"хочу умереть", r"покончить с (собой|жизнью)", r"суицид", r"самоубийств", r"хочу себя убить", r"убить себя", r"не вижу смысла жить",
        r"өмір сүргім келмей", r"өлгім келеді", r"өзімді өлтір", r"өз-өзіме қол жұмса", r"өзіме қол салғым",
        r"want to die", r"kill myself", r"suicid", r"end my life", r"don'?t want to (live|be alive)", r"no reason to live",
    ],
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
    "swallowed_object": [
        r"проглот\w*.{0,30}(батаре|магнит|монет|игруш|таблет|лекарств|химик|отбеливател|шарик|кнопк)", r"(батарейк|батаре|магнит)\w*.{0,25}(проглот|съел|съела|в рот)",
        r"отрави\w*", r"отравлен", r"передозиров", r"выпил\w*.{0,20}(уксус|отбеливател|химик|антифриз|жидкость для)",
        r"жұтып қой", r"(батарейка|магнит)\w*.{0,20}жұт", r"у(ланд|лан)ды", r"артық дозада",
        r"swallow\w*.{0,25}(battery|batteries|magnet|coin|pills|bleach|poison)", r"(battery|magnet).{0,20}swallow", r"overdos", r"poison",
    ],
    "severe_bleeding": [
        r"беремен\w*(?:(?!нет |без |не было).){0,60}(кров|выделен\w* крас)", r"(кров|кровит|кровотеч)\w*(?:(?!нет |без |не было).){0,60}беремен", r"роды.{0,40}(кров|начал)", r"отошли воды", r"отходят воды",
        r"жүкті.{0,60}қан", r"қан.{0,60}жүкті", r"pregnan\w*.{0,60}bleed", r"bleed\w*.{0,60}pregnan", r"water (broke|has broken)", r"in labou?r",
        r"сильн\w* кровотеч", r"кровь не останавлива", r"много крови", r"кровотечение не",
        r"қан кет", r"қан тоқтамай", r"көп қан",
        r"heavy bleeding", r"bleeding (heavily|a lot|badly)", r"won'?t stop bleeding", r"bleeding won'?t stop", r"lots? of blood",
    ],
    "neuro_emergency": [
        r"(удар\w*|ушиб\w*|стукнул\w*|упал\w*|упал)\w*.{0,25}голов\w*.{0,70}(рвот|тошнот|двоит|сознан|кров|сонлив|судорог)", r"(рвот|тошнот|двоит)\w*.{0,50}(удар\w*|ушиб\w*|упал\w*).{0,20}голов",
        r"травм\w* голов", r"черепно", r"двоит\w* в глаз", r"двоение в глаз", r"сотрясени",
        r"бас\w*.{0,15}(ұр|соқ).{0,70}(құс|қосарлан)", r"көзім қосарлан",
        r"(hit|bumped|injur\w*) (my |his |her |the )?head.{0,70}(vomit|double vision|confus|sleepy|blood)", r"head (injury|trauma)", r"double vision",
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


WORD_PATTERNS = {r"суицид", r"самоубийств", r"suicid"}


def danger_flags(answers):
    text = " ".join(str(answers.get(key, "")) for key in TEXT_KEYS).lower().replace("ё", "е")
    found = []
    for flag, patterns in PATTERNS.items():
        for pattern in patterns:
            for match in re.finditer(pattern.replace("ё", "е"), text):
                before = text[max(0, match.start() - 14):match.start()]
                if any(word in before for word in NEGATIONS) and not (flag == "crisis" and pattern not in WORD_PATTERNS):
                    continue
                if flag not in found:
                    found.append(flag)
                break
    return found
