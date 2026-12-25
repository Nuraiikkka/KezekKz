import base64
import binascii
import re
from datetime import time

from django.contrib.auth.models import User
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.text import slugify
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.appointments.models import Appointment

from .models import STAFF_ROLES, Clinic, Doctor, DoctorDay, DoctorTimeOff, Specialty, StaffProfile
from .permissions import IsClinicAdmin, IsStaff, role_of
from .schedule import apply_time_off, day_rules, drop_free_future_slots, ensure_slots
from .templates import SPECIALTY_TEMPLATES

TRANSLIT = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a","b","v","g","d","e","e","zh","z","i","y","k","l","m","n","o","p","r","s","t","u","f","kh","ts","ch","sh","shch","","y","","e","yu","ya"]))
KK_EXTRA = {"ә": "a", "ғ": "g", "қ": "q", "ң": "n", "ө": "o", "ұ": "u", "ү": "u", "һ": "h", "і": "i"}
ACTIVE_VISITS = ["booked", "checked_in", "in_progress"]
MAX_PHOTO_BYTES = 400_000


def make_slug(text, taken, fallback="item"):
    lowered = text.lower()
    latin = "".join(TRANSLIT.get(ch, KK_EXTRA.get(ch, ch)) for ch in lowered)
    base = slugify(latin) or fallback
    slug, n = base, 2
    while slug in taken:
        slug = f"{base}-{n}"
        n += 1
    return slug


def time_ok(value):
    return value


class ClinicStaffSerializer(serializers.ModelSerializer):
    class Meta:
        model = Clinic
        fields = ["id", "name", "slug", "address", "phone", "hours", "map_url", "is_active", "translations"]
        read_only_fields = ["slug"]


class SpecialtyStaffSerializer(serializers.ModelSerializer):
    code = serializers.CharField(required=False, allow_blank=True, max_length=50)

    class Meta:
        model = Specialty
        fields = ["id", "clinic", "code", "name", "visit_minutes", "price", "is_active"]

    def validate_visit_minutes(self, value):
        if value < 5 or value > 120:
            raise serializers.ValidationError("Visit time must be between 5 and 120 minutes.")
        return value

    def validate_price(self, value):
        if value < 0:
            raise serializers.ValidationError("Price cannot be negative.")
        return value

    def validate(self, data):
        clinic = data.get("clinic") or (self.instance.clinic if self.instance else None)
        code = data.get("code") or (self.instance.code if self.instance else "")
        if not code:
            taken = set(Specialty.objects.filter(clinic=clinic).values_list("code", flat=True))
            code = make_slug(data.get("name", "specialty"), taken).replace("-", "_")
        exists = Specialty.objects.filter(clinic=clinic, code=code)
        if self.instance:
            exists = exists.exclude(id=self.instance.id)
        if exists.exists():
            raise serializers.ValidationError({"code": "This specialty already exists in the clinic."})
        data["code"] = code
        return data


class ScheduleDaySerializer(serializers.Serializer):
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()
    break_start = serializers.TimeField(required=False, allow_null=True)
    break_end = serializers.TimeField(required=False, allow_null=True)

    def validate(self, data):
        start, end = data["start_time"], data["end_time"]
        if end <= start:
            raise serializers.ValidationError("The working day must end after it starts.")
        b_start, b_end = data.get("break_start"), data.get("break_end")
        if (b_start is None) != (b_end is None):
            raise serializers.ValidationError("Set both the start and the end of the break.")
        if b_start and b_end:
            if b_end <= b_start:
                raise serializers.ValidationError("The break must end after it starts.")
            if b_start < start or b_end > end:
                raise serializers.ValidationError("The break must be inside the working day.")
        data.setdefault("break_start", None)
        data.setdefault("break_end", None)
        return data


LEGACY_FIELDS = {"work_start", "work_end", "break_start", "break_end", "work_days"}


class DoctorStaffSerializer(serializers.ModelSerializer):
    work_days = serializers.ListField(child=serializers.IntegerField(min_value=0, max_value=6), required=False, write_only=True)
    schedule = ScheduleDaySerializer(many=True, required=False, write_only=True)
    photo_url = serializers.SerializerMethodField()
    specialty_name = serializers.CharField(source="specialty.name", read_only=True)

    class Meta:
        model = Doctor
        fields = [
            "id", "clinic", "specialty", "specialty_name", "full_name", "room", "is_active", "delay_minutes",
            "work_start", "work_end", "break_start", "break_end", "work_days", "schedule", "photo_url", "translations",
        ]
        read_only_fields = ["delay_minutes"]

    def get_photo_url(self, doctor) -> str:
        if doctor.photo_updated is None:
            return ""
        return f"/api/doctors/{doctor.id}/photo/?v={int(doctor.photo_updated.timestamp())}"

    def to_representation(self, doctor):
        data = super().to_representation(doctor)
        rules = day_rules(doctor)
        data["work_days"] = sorted(rules)
        data["schedule"] = [
            {
                "weekday": day,
                "start_time": rule[0].strftime("%H:%M"),
                "end_time": rule[1].strftime("%H:%M"),
                "break_start": rule[2].strftime("%H:%M") if rule[2] else None,
                "break_end": rule[3].strftime("%H:%M") if rule[3] else None,
            }
            for day, rule in sorted(rules.items())
        ]
        return data

    def validate_full_name(self, value):
        if len(value.strip()) < 2:
            raise serializers.ValidationError("Enter the doctor's name.")
        return value.strip()

    def legacy_rows(self, data):
        inst = self.instance
        days = data.get("work_days")
        if days is None:
            days = sorted(day_rules(inst)) if inst else [0, 1, 2, 3, 4, 5]
        if not days:
            raise serializers.ValidationError({"work_days": "Choose at least one working day."})
        base = day_rules(inst).get(min(day_rules(inst))) if inst and day_rules(inst) else (time(9, 0), time(18, 0), time(13, 0), time(14, 0))
        start = data.get("work_start", base[0])
        end = data.get("work_end", base[1])
        b_start = data.get("break_start", base[2])
        b_end = data.get("break_end", base[3])
        if "break_start" not in data and b_start and b_end and (b_start < start or b_end > end):
            b_start = b_end = None
        rows = []
        for day in sorted(set(days)):
            row = ScheduleDaySerializer(
                data={"weekday": day, "start_time": start, "end_time": end, "break_start": b_start, "break_end": b_end}
            )
            if not row.is_valid():
                key = next(iter(row.errors))
                raise serializers.ValidationError({"work_end": next(iter(row.errors[key]))})
            rows.append(row.validated_data)
        return rows

    def validate(self, data):
        specialty = data.get("specialty") or (self.instance.specialty if self.instance else None)
        clinic = data.get("clinic") or (self.instance.clinic if self.instance else None)
        if specialty is not None and clinic is not None and specialty.clinic_id != clinic.id:
            raise serializers.ValidationError({"specialty": "This specialty belongs to another clinic."})

        rows = None
        if "schedule" in data:
            rows = data.pop("schedule")
            days = [r["weekday"] for r in rows]
            if not rows:
                raise serializers.ValidationError({"schedule": "Choose at least one working day."})
            if len(days) != len(set(days)):
                raise serializers.ValidationError({"schedule": "Each weekday can be set only once."})
            for key in LEGACY_FIELDS:
                data.pop(key, None)
        elif LEGACY_FIELDS & set(data) or self.instance is None:
            rows = self.legacy_rows(data)
            for key in LEGACY_FIELDS:
                data.pop(key, None)
        if rows is not None:
            first = sorted(rows, key=lambda r: r["weekday"])[0]
            data["work_start"], data["work_end"] = first["start_time"], first["end_time"]
            data["break_start"], data["break_end"] = first["break_start"], first["break_end"]
            data["work_days"] = ",".join(str(r["weekday"]) for r in sorted(rows, key=lambda r: r["weekday"]))
            data["_rows"] = rows
        return data

    def create(self, validated):
        rows = validated.pop("_rows", None)
        doctor = super().create(validated)
        if rows is not None:
            replace_days(doctor, rows)
        return doctor

    def update(self, instance, validated):
        rows = validated.pop("_rows", None)
        doctor = super().update(instance, validated)
        if rows is not None:
            replace_days(doctor, rows)
        return doctor


def replace_days(doctor, rows):
    doctor.days.all().delete()
    DoctorDay.objects.bulk_create(
        [
            DoctorDay(doctor=doctor, weekday=r["weekday"], start_time=r["start_time"], end_time=r["end_time"], break_start=r["break_start"], break_end=r["break_end"])
            for r in rows
        ]
    )


class TimeOffSerializer(serializers.ModelSerializer):
    class Meta:
        model = DoctorTimeOff
        fields = ["id", "doctor", "date_from", "date_to", "start_time", "end_time", "reason"]
        read_only_fields = ["doctor"]

    def validate(self, data):
        if data["date_to"] < data["date_from"]:
            raise serializers.ValidationError({"date_to": "The end date must not be before the start date."})
        start, end = data.get("start_time"), data.get("end_time")
        if (start is None) != (end is None):
            raise serializers.ValidationError({"end_time": "Set both the start and the end time, or leave both empty for a whole day."})
        if start and end and end <= start:
            raise serializers.ValidationError({"end_time": "The end time must be after the start time."})
        return data


class StaffMeView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=dict)
    def get(self, request):
        profile = getattr(request.user, "staff_profile", None)
        return Response({"username": request.user.username, "role": role_of(request.user), "full_name": profile.full_name if profile else "", "doctor": profile.doctor_id if profile else None})


class ClinicManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=ClinicStaffSerializer(many=True))
    def get(self, request):
        return Response(ClinicStaffSerializer(Clinic.objects.all().order_by("id"), many=True).data)

    @extend_schema(request=ClinicStaffSerializer, responses=ClinicStaffSerializer)
    def post(self, request):
        serializer = ClinicStaffSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        slug = make_slug(serializer.validated_data["name"], set(Clinic.objects.values_list("slug", flat=True)), "clinic")
        clinic = serializer.save(slug=slug)
        return Response(ClinicStaffSerializer(clinic).data, status=201)


class ClinicDetailManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=ClinicStaffSerializer, responses=ClinicStaffSerializer)
    def patch(self, request, pk):
        clinic = get_object_or_404(Clinic, id=pk)
        serializer = ClinicStaffSerializer(clinic, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        clinic = serializer.save()
        if "is_active" in request.data and clinic.is_active:
            for doctor in clinic.doctors.filter(is_active=True):
                ensure_slots(doctor)
        return Response(ClinicStaffSerializer(clinic).data)

    @extend_schema(responses=None)
    def delete(self, request, pk):
        clinic = get_object_or_404(Clinic, id=pk)
        if Appointment.objects.filter(doctor__clinic=clinic).exists() or clinic.doctors.exists():
            return Response({"detail": "This clinic has doctors or visits. Hide it instead of deleting."}, status=400)
        clinic.delete()
        return Response(status=204)


class SpecialtyTemplatesView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response([{"code": c, "name": n, "visit_minutes": m, "price": p} for c, n, m, p in SPECIALTY_TEMPLATES])


class SpecialtyManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=SpecialtyStaffSerializer(many=True))
    def get(self, request):
        qs = Specialty.objects.all().order_by("id")
        if request.query_params.get("clinic"):
            qs = qs.filter(clinic_id=request.query_params["clinic"])
        return Response(SpecialtyStaffSerializer(qs, many=True).data)

    @extend_schema(request=SpecialtyStaffSerializer, responses=SpecialtyStaffSerializer)
    def post(self, request):
        serializer = SpecialtyStaffSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(SpecialtyStaffSerializer(serializer.save()).data, status=201)


class SpecialtyDetailManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=SpecialtyStaffSerializer, responses=SpecialtyStaffSerializer)
    def patch(self, request, pk):
        specialty = get_object_or_404(Specialty, id=pk)
        serializer = SpecialtyStaffSerializer(specialty, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        specialty = serializer.save()
        if "visit_minutes" in request.data:
            for doctor in specialty.doctors.filter(is_active=True):
                drop_free_future_slots(doctor)
                ensure_slots(doctor)
        return Response(SpecialtyStaffSerializer(specialty).data)

    @extend_schema(responses=None)
    def delete(self, request, pk):
        specialty = get_object_or_404(Specialty, id=pk)
        if specialty.doctors.exists():
            return Response({"detail": "Doctors use this specialty. Hide it instead of deleting."}, status=400)
        specialty.delete()
        return Response(status=204)


SCHEDULE_FIELDS = {"work_start", "work_end", "break_start", "break_end", "work_days", "schedule"}


class DoctorManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=DoctorStaffSerializer(many=True))
    def get(self, request):
        qs = Doctor.objects.all().select_related("specialty").order_by("id")
        if request.query_params.get("clinic"):
            qs = qs.filter(clinic_id=request.query_params["clinic"])
        return Response(DoctorStaffSerializer(qs, many=True).data)

    @extend_schema(request=DoctorStaffSerializer, responses=DoctorStaffSerializer)
    def post(self, request):
        serializer = DoctorStaffSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        doctor = serializer.save()
        ensure_slots(doctor)
        return Response(DoctorStaffSerializer(doctor).data, status=201)


class DoctorDetailManageView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=DoctorStaffSerializer, responses=DoctorStaffSerializer)
    def patch(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        serializer = DoctorStaffSerializer(doctor, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        doctor = serializer.save()
        if SCHEDULE_FIELDS & set(request.data) or "specialty" in request.data:
            drop_free_future_slots(doctor)
        if SCHEDULE_FIELDS & set(request.data) or "specialty" in request.data or request.data.get("is_active") is True:
            ensure_slots(doctor)
        return Response(DoctorStaffSerializer(doctor).data)

    @extend_schema(responses=None)
    def delete(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        if doctor.appointments.exists():
            return Response({"detail": "This doctor has visits. Hide the doctor instead of deleting."}, status=400)
        doctor.delete()
        return Response(status=204)


class DoctorSlotsView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=None, responses=dict)
    def post(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        days = min(max(int(request.data.get("days", 14)), 1), 60)
        return Response({"created": ensure_slots(doctor, days)})


class DoctorPhotoView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=dict, responses=DoctorStaffSerializer)
    def post(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        image = request.data.get("image", "")
        match = re.match(r"^data:(image/(?:jpeg|png|webp));base64,(.+)$", image, re.S)
        if not match:
            return Response({"image": ["Upload a JPEG, PNG or WebP picture."]}, status=400)
        try:
            raw = base64.b64decode(match.group(2), validate=True)
        except (binascii.Error, ValueError):
            return Response({"image": ["The picture could not be read."]}, status=400)
        if len(raw) > MAX_PHOTO_BYTES:
            return Response({"image": ["The picture is too big (maximum 400 KB)."]}, status=400)
        magic = {"image/jpeg": b"\xff\xd8", "image/png": b"\x89PNG", "image/webp": b"RIFF"}[match.group(1)]
        if not raw.startswith(magic):
            return Response({"image": ["The file is not a real picture."]}, status=400)
        doctor.photo = raw
        doctor.photo_type = match.group(1)
        doctor.photo_updated = timezone.now()
        doctor.save()
        return Response(DoctorStaffSerializer(doctor).data)

    @extend_schema(responses=DoctorStaffSerializer)
    def delete(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        doctor.photo = None
        doctor.photo_type = ""
        doctor.photo_updated = None
        doctor.save()
        return Response(DoctorStaffSerializer(doctor).data)


class DoctorPhotoPublicView(APIView):
    @extend_schema(responses=None)
    def get(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk, is_active=True)
        if not doctor.photo:
            return HttpResponse(status=404)
        response = HttpResponse(bytes(doctor.photo), content_type=doctor.photo_type or "image/jpeg")
        response["Cache-Control"] = "public, max-age=86400"
        return response


class TimeOffView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=TimeOffSerializer(many=True))
    def get(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        qs = doctor.time_off.filter(date_to__gte=timezone.localdate())
        return Response(TimeOffSerializer(qs, many=True).data)

    @extend_schema(request=TimeOffSerializer, responses=dict)
    def post(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        serializer = TimeOffSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        off = serializer.save(doctor=doctor)
        removed, booked = apply_time_off(off)
        return Response({**TimeOffSerializer(off).data, "free_slots_removed": removed, "booked_visits_in_range": booked}, status=201)


class TimeOffDetailView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=None)
    def delete(self, request, pk):
        off = get_object_or_404(DoctorTimeOff, id=pk)
        doctor = off.doctor
        off.delete()
        ensure_slots(doctor)
        return Response(status=204)


class AccountSerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=[r for r, _ in STAFF_ROLES])
    doctor = serializers.IntegerField(required=False, allow_null=True)
    full_name = serializers.CharField(max_length=200, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(write_only=True, required=False, min_length=8)


def account_data(user):
    profile = getattr(user, "staff_profile", None)
    return {
        "id": user.id,
        "username": user.username,
        "role": role_of(user),
        "full_name": profile.full_name if profile else "",
        "is_active": user.is_active,
        "doctor": profile.doctor_id if profile else None,
    }


def other_admins(excluding):
    return [u for u in User.objects.filter(is_staff=True, is_active=True).exclude(id=excluding.id) if role_of(u) == "admin"]


class AccountsView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=dict)
    def get(self, request):
        return Response([account_data(u) for u in User.objects.filter(is_staff=True).order_by("id")])

    @extend_schema(request=AccountSerializer, responses=dict)
    def post(self, request):
        serializer = AccountSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if "password" not in data:
            return Response({"password": ["Enter a password of at least 8 characters."]}, status=400)
        if User.objects.filter(username__iexact=data["username"]).exists():
            return Response({"username": ["This username is already used."]}, status=400)
        user = User.objects.create_user(username=data["username"], password=data["password"], is_staff=True)
        doctor = None
        if data["role"] == "doctor":
            doctor = Doctor.objects.filter(id=data.get("doctor")).first()
            if doctor is None:
                user.delete()
                return Response({"doctor": ["Choose the doctor for this account."]}, status=400)
        StaffProfile.objects.create(user=user, role=data["role"], full_name=data.get("full_name", ""), doctor=doctor)
        return Response(account_data(user), status=201)


class AccountDetailView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(request=AccountSerializer, responses=dict)
    def patch(self, request, pk):
        user = get_object_or_404(User, id=pk, is_staff=True)
        serializer = AccountSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        losing_admin = (data.get("role") and data["role"] != "admin") or data.get("is_active") is False
        if losing_admin and role_of(user) == "admin" and not other_admins(user):
            return Response({"detail": ["There must be at least one active administrator."]}, status=400)
        profile, _ = StaffProfile.objects.get_or_create(user=user, defaults={"role": role_of(user)})
        if "role" in data:
            profile.role = data["role"]
        if "full_name" in data:
            profile.full_name = data["full_name"]
        if "doctor" in data:
            profile.doctor = Doctor.objects.filter(id=data["doctor"]).first() if data["doctor"] else None
        if profile.role == "doctor" and profile.doctor_id is None:
            return Response({"doctor": ["Choose the doctor for this account."]}, status=400)
        profile.save()
        if "is_active" in data:
            user.is_active = data["is_active"]
        if "password" in data:
            user.set_password(data["password"])
        user.save()
        return Response(account_data(user))

    @extend_schema(responses=None)
    def delete(self, request, pk):
        user = get_object_or_404(User, id=pk, is_staff=True)
        if user.id == request.user.id:
            return Response({"detail": "You cannot delete your own account."}, status=400)
        if role_of(user) == "admin" and not other_admins(user):
            return Response({"detail": "There must be at least one active administrator."}, status=400)
        user.delete()
        return Response(status=204)
