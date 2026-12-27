from django.utils import timezone
from rest_framework import serializers

from apps.clinics.lang import current_lang

from apps.clinics.models import TimeSlot
from apps.intake.models import Intake
from apps.intake.routing import all_red_flags, need_emergency

from .identity import is_owner, phone_conflict
from .models import PAYMENT_METHODS, RECORD_KINDS, Appointment, FamilyMember, MedicalRecord, Patient, Payment
from .payments import luhn_ok
from .names import check_person_name
from .queue import get_no_show_risk, get_queue_info, next_queue_number


def normalize_phone(value):
    phone = value.replace(" ", "").replace("-", "")
    if phone.startswith("8"):
        phone = "+7" + phone[1:]
    if len(phone) != 12 or not phone.startswith("+7") or not phone[1:].isdigit():
        texts = {
            "ru": "Введите телефон в формате +77011234567.",
            "kk": "Телефонды +77011234567 форматында енгізіңіз.",
            "en": "Enter a phone like +77011234567.",
        }
        raise serializers.ValidationError(texts[current_lang()])
    return phone


class PatientInputSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=200, error_messages={"required": "Name is required."})
    phone = serializers.CharField(max_length=20, error_messages={"required": "Phone number is required."})

    def validate_phone(self, value):
        return normalize_phone(value)

    def validate_full_name(self, value):
        return check_person_name(value)


def age_of(birth_date):
    if birth_date is None:
        return None
    today = timezone.localdate()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))


class FamilyMemberSerializer(serializers.ModelSerializer):
    age = serializers.SerializerMethodField()
    birth_date = serializers.DateField()
    full_name = serializers.CharField(max_length=200)

    def validate_full_name(self, value):
        return check_person_name(value)

    class Meta:
        model = FamilyMember
        fields = ["id", "full_name", "birth_date", "relation", "age"]

    def get_age(self, member) -> int:
        return age_of(member.birth_date)

    def validate_birth_date(self, value):
        if value > timezone.localdate():
            raise serializers.ValidationError("The birth date cannot be in the future.")
        if age_of(value) > 120:
            raise serializers.ValidationError("Check the birth date.")
        return value


class NeedsSerializer(serializers.Serializer):
    wheelchair = serializers.BooleanField(required=False, default=False)
    escort = serializers.BooleanField(required=False, default=False)
    interpreter = serializers.BooleanField(required=False, default=False)
    language = serializers.ChoiceField(choices=["", "ru", "kk", "en"], required=False, allow_blank=True, default="")


SLOT_TEXTS = {
    "missing": {"ru": "Время не найдено.", "kk": "Уақыт табылмады.", "en": "Slot not found."},
    "taken": {"ru": "Это время уже занято. Выберите другое.", "kk": "Бұл уақыт бос емес. Басқасын таңдаңыз.", "en": "This slot is not free anymore."},
    "past": {"ru": "Это время уже прошло.", "kk": "Бұл уақыт өтіп кетті.", "en": "This slot is in the past."},
    "inactive": {"ru": "Этот врач сейчас не принимает.", "kk": "Бұл дәрігер қазір қабылдамайды.", "en": "This doctor is not taking visits now."},
    "other": {"ru": "Это время у другого специалиста.", "kk": "Бұл уақыт басқа маманға тиесілі.", "en": "This slot is for another specialist."},
}


BOOKING_TEXTS = {
    "limit": {
        "ru": "У этого пациента уже 3 активные записи. Отмените одну из них или дождитесь приёма.",
        "kk": "Бұл науқастың 3 белсенді жазылуы бар. Біреуін болдырмаңыз немесе қабылдауды күтіңіз.",
        "en": "This patient already has 3 active appointments. Cancel one or wait for the visit.",
    },
    "same_doctor": {
        "ru": "У вас уже есть активная запись к этому врачу. Перенесите её вместо новой.",
        "kk": "Бұл дәрігерге белсенді жазылуыңыз бар. Жаңасының орнына ауыстырыңыз.",
        "en": "You already have an active appointment with this doctor. Reschedule it instead.",
    },
    "overlap": {
        "ru": "В это время у пациента уже есть другая запись. Выберите другое время.",
        "kk": "Бұл уақытта науқастың басқа жазылуы бар. Басқа уақыт таңдаңыз.",
        "en": "The patient already has another appointment at this time. Choose another time.",
    },
    "ack103": {
        "ru": "Подтвердите, что вы поняли: при таких симптомах нужно звонить 103.",
        "kk": "Мұндай белгілерде 103-ке қоңырау шалу керек екенін түсінгеніңізді растаңыз.",
        "en": "Please confirm that you understand: with these symptoms you should call 103.",
    },
}

MAX_ACTIVE = 3


def booking_rule_error(patient, member, slot):
    if patient is None:
        return None
    from .models import ACTIVE_STATUSES

    active = Appointment.objects.filter(patient=patient, family_member=member, status__in=ACTIVE_STATUSES, slot__end__gt=timezone.now())
    lang = current_lang()
    if active.count() >= MAX_ACTIVE:
        return {"detail": BOOKING_TEXTS["limit"][lang], "code": "booking_limit"}
    if active.filter(slot__start__lt=slot.end, slot__end__gt=slot.start).exists():
        return {"slot_id": BOOKING_TEXTS["overlap"][lang], "code": "booking_overlap"}
    if active.filter(doctor=slot.doctor).exists():
        return {"detail": BOOKING_TEXTS["same_doctor"][lang], "code": "same_doctor"}
    return None


class BookingSerializer(serializers.Serializer):
    intake_id = serializers.IntegerField()
    slot_id = serializers.IntegerField()
    specialty_code = serializers.CharField(required=False)
    patient = PatientInputSerializer()
    family_member_id = serializers.IntegerField(required=False, allow_null=True)
    same_person = serializers.BooleanField(required=False, allow_null=True, default=None)
    relation = serializers.ChoiceField(choices=["child", "parent", "spouse", "other"], required=False, default="other")
    ack_103 = serializers.BooleanField(required=False, default=False)
    needs = NeedsSerializer(required=False)

    def validate(self, data):
        intake = Intake.objects.filter(id=data["intake_id"]).first()
        if intake is None:
            raise serializers.ValidationError({"intake_id": "Intake not found."})
        if Appointment.objects.filter(intake=intake).exists():
            texts = {
                "ru": "Эта анкета уже использована. Пройдите анкету заново.",
                "kk": "Бұл сауалнама қолданылып қойған. Сауалнаманы қайта толтырыңыз.",
                "en": "This questionnaire was already used. Please fill it in again.",
            }
            raise serializers.ValidationError({"intake_id": texts[current_lang()], "code": "intake_used"})

        lang = current_lang()
        slot = TimeSlot.objects.filter(id=data["slot_id"]).first()
        if slot is None:
            raise serializers.ValidationError({"slot_id": SLOT_TEXTS["missing"][lang]})
        if slot.is_booked:
            raise serializers.ValidationError({"slot_id": SLOT_TEXTS["taken"][lang], "code": "slot_taken"})
        if slot.start < timezone.now():
            raise serializers.ValidationError({"slot_id": SLOT_TEXTS["past"][lang], "code": "slot_taken"})
        if not slot.doctor.is_active or not slot.doctor.specialty.is_active:
            raise serializers.ValidationError({"slot_id": SLOT_TEXTS["inactive"][lang], "code": "slot_taken"})

        if need_emergency(intake.answers) and not data.get("ack_103"):
            raise serializers.ValidationError({"detail": BOOKING_TEXTS["ack103"][lang], "code": "ack103"})

        request = self.context.get("request")
        owner_token = request.headers.get("X-Patient-Token", "") if request else ""
        conflict, mode = phone_conflict(data["patient"]["phone"], data["patient"]["full_name"], data.get("same_person"), owner_token)
        if conflict:
            raise serializers.ValidationError(conflict)
        data["identity_mode"] = mode

        code = data.get("specialty_code") or intake.specialty.code
        if slot.doctor.clinic != intake.clinic or slot.doctor.specialty.code != code:
            raise serializers.ValidationError({"slot_id": SLOT_TEXTS["other"][lang]})

        member_id = data.get("family_member_id")
        if member_id:
            request = self.context.get("request")
            token = request.headers.get("X-Patient-Token", "") if request else ""
            owner = Patient.objects.filter(phone=data["patient"]["phone"]).first()
            if not token or owner is None or owner.api_token != token:
                raise serializers.ValidationError({"family_member_id": "Log in to book for a family member."})
            member = owner.family.filter(id=member_id).first()
            if member is None:
                raise serializers.ValidationError({"family_member_id": "Family member not found."})
            data["member"] = member

        member_age = age_of(data["member"].birth_date) if data.get("member") else None
        group = intake.answers.get("age_group")
        if member_age is not None and ((member_age < 18 and group in ("adult", "senior")) or (member_age >= 18 and group == "child")):
            texts = {
                "ru": "Возраст в анкете не совпадает с возрастом выбранного человека. Пройдите анкету заново и выберите правильный возраст.",
                "kk": "Сауалнамадағы жас таңдалған адамның жасына сәйкес келмейді. Сауалнаманы қайта толтырып, дұрыс жасты таңдаңыз.",
                "en": "The age in the questionnaire does not match the selected person. Fill it in again with the right age.",
            }
            raise serializers.ValidationError({"detail": texts[lang], "code": "age_mismatch"})

        person = data.get("member")
        check_rules = True
        if person is None and mode == "other":
            owner_row = Patient.objects.filter(phone=data["patient"]["phone"]).first()
            person = owner_row.family.filter(full_name__iexact=data["patient"]["full_name"]).first() if owner_row else None
            check_rules = person is not None
        rule = booking_rule_error(Patient.objects.filter(phone=data["patient"]["phone"]).first(), person, slot) if check_rules else None
        if rule:
            raise serializers.ValidationError(rule)

        data["intake"] = intake
        data["slot"] = slot
        return data

    def create(self, data):
        patient, created = Patient.objects.get_or_create(
            phone=data["patient"]["phone"],
            defaults={"full_name": data["patient"]["full_name"]},
        )
        slot = data["slot"]

        if data.get("identity_mode") == "other" and not data.get("member"):
            data["member"] = patient.family.filter(full_name__iexact=data["patient"]["full_name"]).first() or FamilyMember.objects.create(
                patient=patient, full_name=data["patient"]["full_name"], relation=data.get("relation", "other")
            )

        request = self.context.get("request")
        owner_token = request.headers.get("X-Patient-Token", "") if request else ""
        conditions = data["intake"].answers.get("conditions_text", "")
        member = data.get("member")
        if conditions and member is not None and not member.conditions:
            member.conditions = conditions
            member.save()
        elif conditions and member is None and not patient.conditions and (created or is_owner(patient, owner_token)):
            patient.conditions = conditions
            patient.save()

        appointment = Appointment.objects.create(
            patient=patient,
            doctor=slot.doctor,
            slot=slot,
            intake=data["intake"],
            family_member=data.get("member"),
            needs={key: value for key, value in data.get("needs", {}).items() if value},
            urgency=data["intake"].urgency,
            queue_number=next_queue_number(slot.doctor, slot.start),
        )

        slot.is_booked = True
        slot.save()
        return appointment


class QueueInfoSerializer(serializers.Serializer):
    position = serializers.IntegerField(allow_null=True)
    people_ahead = serializers.IntegerField()
    wait_minutes = serializers.IntegerField(allow_null=True)
    visit_minutes = serializers.IntegerField(allow_null=True)
    real_data = serializers.BooleanField()
    is_today = serializers.BooleanField()


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["method", "amount", "status", "card_last4", "receipt_number", "paid_at", "confirmed_by"]


class AppointmentSerializer(serializers.ModelSerializer):
    clinic = serializers.CharField(source="doctor.clinic.display_name")
    doctor = serializers.CharField(source="doctor.display_name")
    room = serializers.CharField(source="doctor.room")
    specialty = serializers.CharField(source="doctor.specialty.name")
    specialty_code = serializers.CharField(source="doctor.specialty.code")
    clinic_slug = serializers.CharField(source="doctor.clinic.slug")
    clinic_address = serializers.CharField(source="doctor.clinic.display_address")
    slot_start = serializers.DateTimeField(source="slot.start")
    slot_id = serializers.IntegerField(read_only=True)
    first_name = serializers.SerializerMethodField()
    queue = serializers.SerializerMethodField()
    price = serializers.SerializerMethodField()
    billed = serializers.SerializerMethodField()
    doctor_delay = serializers.IntegerField(source="doctor.delay_minutes")
    doctor_photo = serializers.SerializerMethodField()
    for_member = serializers.SerializerMethodField()
    payment = PaymentSerializer(read_only=True, allow_null=True)
    offer = serializers.SerializerMethodField()
    telegram_connected = serializers.SerializerMethodField()
    has_profile = serializers.SerializerMethodField()
    emergency = serializers.SerializerMethodField()
    crisis = serializers.SerializerMethodField()
    can_set_pin = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "token",
            "status",
            "queue_number",
            "urgency",
            "urgency_confirmed",
            "rating",
            "rating_comment",
            "patient_confirmed",
            "wants_earlier",
            "price",
            "billed",
            "doctor_delay",
            "doctor_photo",
            "for_member",
            "needs",
            "payment",
            "offer",
            "telegram_connected",
            "has_profile",
            "emergency",
            "crisis",
            "can_set_pin",
            "clinic",
            "doctor",
            "room",
            "specialty",
            "specialty_code",
            "clinic_slug",
            "clinic_address",
            "slot_start",
            "slot_id",
            "first_name",
            "queue",
        ]

    def get_doctor_photo(self, appointment) -> str:
        doctor = appointment.doctor
        if doctor.photo_updated is None:
            return ""
        return f"/api/doctors/{doctor.id}/photo/?v={int(doctor.photo_updated.timestamp())}"

    def get_for_member(self, appointment) -> dict:
        member = appointment.family_member
        if member is None:
            return None
        return {"id": member.id, "name": member.full_name, "relation": member.relation, "age": age_of(member.birth_date)}

    def get_price(self, appointment) -> int:
        if appointment.final_price is not None:
            return appointment.final_price
        return appointment.doctor.specialty.price

    def get_billed(self, appointment) -> bool:
        return appointment.final_price is not None

    def get_first_name(self, appointment) -> str:
        return appointment.patient.full_name.split()[0]

    def get_queue(self, appointment) -> QueueInfoSerializer:
        return get_queue_info(appointment)

    def get_emergency(self, appointment) -> bool:
        return bool(appointment.intake) and need_emergency(appointment.intake.answers)

    def get_crisis(self, appointment) -> bool:
        return bool(appointment.intake) and "crisis" in all_red_flags(appointment.intake.answers)

    def get_can_set_pin(self, appointment) -> bool:
        patient = appointment.patient
        if patient.pin_hash:
            return False
        first = patient.appointments.order_by("id").values_list("id", flat=True).first()
        return first == appointment.id

    def get_has_profile(self, appointment) -> bool:
        return bool(appointment.patient.pin_hash)

    def get_telegram_connected(self, appointment) -> bool:
        return bool(appointment.patient.telegram_chat_id)

    def get_offer(self, appointment) -> dict:
        slot = appointment.offered_slot
        if slot is None:
            return None
        return {
            "slot_start": slot.start,
            "doctor": slot.doctor.display_name,
            "room": slot.doctor.room,
            "minutes_left": max(0, 10 - int((timezone.now() - appointment.offered_at).total_seconds() // 60)),
        }


class StaffAppointmentSerializer(AppointmentSerializer):
    patient_name = serializers.CharField(source="patient.full_name")
    patient_phone = serializers.CharField(source="patient.phone")
    reasons = serializers.JSONField(source="intake.reasons", default=list)
    patient_id = serializers.IntegerField(source="patient.id")
    no_show_risk = serializers.SerializerMethodField()
    intake_summary = serializers.SerializerMethodField()

    class Meta(AppointmentSerializer.Meta):
        fields = ["id", "patient_id", "patient_name", "patient_phone", "reasons", "no_show_risk", "intake_summary"] + AppointmentSerializer.Meta.fields

    def get_no_show_risk(self, appointment) -> str:
        return get_no_show_risk(appointment)

    def get_intake_summary(self, appointment) -> dict:
        answers = appointment.intake.answers if appointment.intake else {}
        keys = ["age_group", "reason", "reason_text", "duration", "pain_level", "symptoms", "symptoms_text", "has_conditions", "conditions_text", "visit_type"]
        return {key: answers.get(key) for key in keys if answers.get(key) not in (None, "", [])}


class StaffUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Appointment
        fields = ["urgency", "urgency_confirmed", "status", "final_price"]
        extra_kwargs = {"final_price": {"min_value": 0}}


class RatingSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True)


class MoveSerializer(serializers.Serializer):
    slot_id = serializers.IntegerField()


class EarlierSerializer(serializers.Serializer):
    wants = serializers.BooleanField()


class PaySerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=[code for code, name in PAYMENT_METHODS])
    card_number = serializers.CharField(required=False, allow_blank=True)
    iin = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        if data["method"] == "card":
            number = data.get("card_number", "").replace(" ", "")
            if len(number) != 16 or not number.isdigit() or not luhn_ok(number):
                raise serializers.ValidationError({"card_number": "Enter a valid card number."})
            data["card_number"] = number
        if data["method"] == "insurance":
            iin = data.get("iin", "").replace(" ", "")
            if len(iin) != 12 or not iin.isdigit():
                raise serializers.ValidationError({"iin": "IIN must have 12 digits."})
            data["iin"] = iin
        return data


class StaffPaySerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=[code for code, name in PAYMENT_METHODS])
    iin = serializers.CharField(required=False, allow_blank=True)

    def validate(self, data):
        if data["method"] == "insurance":
            iin = data.get("iin", "").replace(" ", "")
            if len(iin) != 12 or not iin.isdigit():
                raise serializers.ValidationError({"iin": "IIN must have 12 digits."})
            data["iin"] = iin
        return data


class PatientProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = ["id", "full_name", "phone", "birth_date", "conditions"]
        read_only_fields = ["id", "phone"]

    def validate_full_name(self, value):
        return check_person_name(value)


class MedicalRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalRecord
        fields = ["id", "kind", "title", "text", "author", "appointment", "family_member", "created_at"]
        read_only_fields = ["id", "author", "created_at"]

    def validate_kind(self, value):
        if value not in [code for code, name in RECORD_KINDS]:
            raise serializers.ValidationError("Wrong kind.")
        return value


class PinSerializer(serializers.Serializer):
    pin = serializers.CharField()

    def validate_pin(self, value):
        if not value.isdigit() or not 4 <= len(value) <= 6:
            raise serializers.ValidationError("PIN must have 4 to 6 digits.")
        return value


class SetPinSerializer(PinSerializer):
    token = serializers.UUIDField()


class LoginSerializer(PinSerializer):
    phone = serializers.CharField()

    def validate_phone(self, value):
        return normalize_phone(value)


class RegisterSerializer(PinSerializer):
    full_name = serializers.CharField(max_length=200, error_messages={"required": "Name is required."})
    phone = serializers.CharField()

    def validate_full_name(self, value):
        return check_person_name(value)

    def validate_phone(self, value):
        return normalize_phone(value)


class NonceSerializer(serializers.Serializer):
    nonce = serializers.CharField(max_length=40)
