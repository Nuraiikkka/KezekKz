import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.conf import settings
from django.db.models import Q
from django.utils import timezone
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from apps.clinics.lang import current_lang
from apps.clinics.permissions import IsClinicAdmin, IsDoctorRole, IsStaff
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import Appointment, MedicalRecord, Patient, TelegramLogin
from .waitlist import close_stale_visits
from .serializers import (
    AppointmentSerializer,
    FamilyMemberSerializer,
    LoginSerializer,
    MedicalRecordSerializer,
    NonceSerializer,
    PinSerializer,
    PatientProfileSerializer,
    RegisterSerializer,
    SetPinSerializer,
    StaffAppointmentSerializer,
)


def get_patient(request):
    token = request.headers.get("X-Patient-Token", "")
    if not token:
        return None
    return Patient.objects.filter(api_token=token).first()


def last_visit(patient, member=None, only_member=False):
    visits = patient.appointments.filter(status__in=["checked_in", "in_progress", "completed"])
    if only_member:
        visits = visits.filter(family_member=member)
    visit = visits.order_by("-slot__start").first()
    return visit.slot.start if visit else None


def card(patient, staff=False, member=None):
    close_stale_visits()
    visits = patient.appointments.select_related("doctor", "slot", "family_member").order_by("-slot__start")
    records = patient.records.all()
    profile = PatientProfileSerializer(patient).data
    if staff:
        visits = visits.filter(family_member=member)
        records = records.filter(family_member=member)
        if member is not None:
            profile = {
                **profile,
                "full_name": member.full_name,
                "birth_date": member.birth_date,
                "conditions": member.conditions,
                "member_id": member.id,
                "relation": member.relation,
                "age": FamilyMemberSerializer(member).data["age"],
                "contact_name": patient.full_name,
            }
    serializer = StaffAppointmentSerializer if staff else AppointmentSerializer
    return {
        "profile": profile,
        "last_visit": last_visit(patient, member, only_member=staff),
        "visits": serializer(visits, many=True).data,
        "records": MedicalRecordSerializer(records, many=True).data,
        "family": FamilyMemberSerializer(patient.family.all(), many=True).data,
    }


def open_session(patient):
    patient.api_token = secrets.token_hex(24)
    patient.save()
    return {"token": patient.api_token, **card(patient)}


class FamilyListView(APIView):
    @extend_schema(responses=FamilyMemberSerializer(many=True))
    def get(self, request):
        patient = get_patient(request)
        if patient is None:
            return Response(status=401)
        return Response(FamilyMemberSerializer(patient.family.all(), many=True).data)

    @extend_schema(request=FamilyMemberSerializer, responses=FamilyMemberSerializer)
    def post(self, request):
        patient = get_patient(request)
        if patient is None:
            return Response(status=401)
        if patient.family.count() >= 10:
            return Response({"detail": ["You can add up to 10 family members."]}, status=400)
        serializer = FamilyMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = serializer.save(patient=patient)
        return Response(FamilyMemberSerializer(member).data, status=201)


class FamilyDeleteView(APIView):
    @extend_schema(responses=None)
    def delete(self, request, pk):
        patient = get_patient(request)
        if patient is None:
            return Response(status=401)
        member = get_object_or_404(patient.family, id=pk)
        member.delete()
        return Response(status=204)


class PatientSetPinView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=SetPinSerializer, responses=dict)
    def post(self, request):
        serializer = SetPinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = get_object_or_404(Appointment, token=serializer.validated_data["token"])
        patient = appointment.patient
        if patient.pin_hash:
            return Response({"pin": ["The profile already has a PIN. Please log in."]}, status=400)
        first = patient.appointments.order_by("id").values_list("id", flat=True).first()
        if first != appointment.id:
            texts = {
                "ru": "Профиль нельзя создать по этой записи. Войдите через Telegram, там номер подтверждается.",
                "kk": "Бұл жазылу арқылы профиль жасау мүмкін емес. Telegram арқылы кіріңіз, онда нөмір расталады.",
                "en": "A profile cannot be created from this booking. Log in with Telegram, where the number is verified.",
            }
            return Response({"pin": [texts[current_lang()]]}, status=403)

        patient.pin_hash = make_password(serializer.validated_data["pin"])
        patient.save()
        return Response(open_session(patient), status=201)


class PatientRegisterView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=RegisterSerializer, responses=dict)
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        patient, created = Patient.objects.get_or_create(phone=data["phone"], defaults={"full_name": data["full_name"]})
        if patient.pin_hash:
            return Response({"phone": ["A profile with this phone already exists. Please log in."]}, status=400)
        same_first = patient.full_name.split()[:1] and data["full_name"].split()[:1] and patient.full_name.split()[0].casefold() == data["full_name"].split()[0].casefold()
        if not created and not patient.reset_open and not same_first and (patient.appointments.exists() or patient.records.exists()):
            texts = {
                "ru": "Этот номер уже есть в клинике. Войдите через Telegram, там номер подтверждается.",
                "kk": "Бұл нөмір клиникада бар. Telegram арқылы кіріңіз, онда нөмір расталады.",
                "en": "This number is already known to the clinic. Log in with Telegram, where the number is verified.",
            }
            return Response({"phone": [texts[current_lang()]]}, status=403)

        patient.pin_hash = make_password(data["pin"])
        patient.reset_open = False
        if not patient.full_name:
            patient.full_name = data["full_name"]
        patient.save()
        return Response(open_session(patient), status=201)


class TelegramLoginStartView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=None, responses=dict)
    def post(self, request):
        if not settings.TELEGRAM_BOT_USERNAME:
            return Response({"detail": "Telegram login is not set up."}, status=400)
        nonce = secrets.token_hex(8)
        TelegramLogin.objects.create(nonce=nonce)
        return Response({"nonce": nonce, "link": f"https://t.me/{settings.TELEGRAM_BOT_USERNAME}?start=login_{nonce}"})


class TelegramLoginCheckView(APIView):
    @extend_schema(request=NonceSerializer, responses=dict)
    def post(self, request):
        serializer = NonceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        login = TelegramLogin.objects.filter(nonce=serializer.validated_data["nonce"]).first()
        if login is None or login.created_at < timezone.now() - timedelta(minutes=10):
            return Response({"detail": "The login link has expired."}, status=400)
        if login.patient is None:
            return Response({"waiting": True})

        patient = login.patient
        login.delete()
        return Response(open_session(patient))


class PatientLoginView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses=dict)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient = Patient.objects.filter(phone=serializer.validated_data["phone"]).first()
        if patient is None or not patient.pin_hash:
            return Response({"detail": "Wrong phone or PIN."}, status=400)
        if not check_password(serializer.validated_data["pin"], patient.pin_hash):
            return Response({"detail": "Wrong phone or PIN."}, status=400)
        return Response(open_session(patient))


class PatientMeView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        patient = get_patient(request)
        if patient is None:
            return Response({"detail": "Please log in."}, status=401)
        return Response(card(patient))

    @extend_schema(request=PatientProfileSerializer, responses=dict)
    def patch(self, request):
        patient = get_patient(request)
        if patient is None:
            return Response({"detail": "Please log in."}, status=401)
        serializer = PatientProfileSerializer(patient, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(card(patient))


class PatientChangePinView(APIView):
    @extend_schema(request=PinSerializer, responses=dict)
    def post(self, request):
        patient = get_patient(request)
        if patient is None:
            return Response({"detail": "Please log in."}, status=401)
        serializer = PinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        patient.pin_hash = make_password(serializer.validated_data["pin"])
        patient.save()
        return Response({"ok": True})


class StaffPatientListView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=PatientProfileSerializer(many=True))
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        patients = Patient.objects.all()
        if query:
            patients = patients.filter(Q(full_name__icontains=query) | Q(phone__icontains=query))
        return Response(PatientProfileSerializer(patients.order_by("full_name")[:30], many=True).data)


class StaffPatientDetailView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=dict)
    def get(self, request, pk):
        patient = get_object_or_404(Patient, id=pk)
        member = get_object_or_404(patient.family, id=request.query_params["member"]) if request.query_params.get("member", "").isdigit() else None
        return Response(card(patient, staff=True, member=member))


class StaffRecordCreateView(APIView):
    permission_classes = [IsDoctorRole]

    @extend_schema(request=MedicalRecordSerializer, responses=dict)
    def post(self, request, pk):
        patient = get_object_or_404(Patient, id=pk)
        serializer = MedicalRecordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment = serializer.validated_data.get("appointment")
        if appointment is not None and appointment.patient_id != patient.id:
            return Response({"appointment": ["This visit belongs to another patient."]}, status=400)
        member = serializer.validated_data.get("family_member")
        if member is not None and member.patient_id != patient.id:
            return Response({"family_member": ["This person belongs to another card."]}, status=400)
        if appointment is not None and appointment.family_member_id != (member.id if member else None):
            return Response({"appointment": ["This visit belongs to another person."]}, status=400)
        serializer.save(patient=patient, author=request.user.username)
        return Response(card(patient, staff=True, member=member), status=201)


class StaffResetPinView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=None, responses=dict)
    def post(self, request, pk):
        patient = get_object_or_404(Patient, id=pk)
        patient.pin_hash = ""
        patient.api_token = ""
        patient.reset_open = True
        patient.save()
        return Response(card(patient, staff=True))
