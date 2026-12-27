from datetime import timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from apps.clinics.permissions import IsClinicAdmin, IsStaff, own_doctor_id
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.appointments.notify import notify_delay, notify_queue
from apps.appointments.waitlist import expire_offers

from .models import Clinic, Doctor, Specialty, TimeSlot
from .schedule import refresh_all_slots_if_needed
from .serializers import (
    ClinicSerializer,
    DoctorDelaySerializer,
    DoctorSerializer,
    SpecialtySerializer,
    TimeSlotSerializer,
)


class ClinicListView(generics.ListAPIView):
    queryset = Clinic.objects.filter(is_active=True).order_by("id")
    serializer_class = ClinicSerializer


class SpecialtyListView(generics.ListAPIView):
    serializer_class = SpecialtySerializer

    def get_queryset(self):
        clinic = get_object_or_404(Clinic, slug=self.kwargs["slug"], is_active=True)
        return Specialty.objects.filter(clinic=clinic, is_active=True).order_by("id")


class DoctorListView(generics.ListAPIView):
    serializer_class = DoctorSerializer

    def get_queryset(self):
        clinic = get_object_or_404(Clinic, slug=self.kwargs["slug"], is_active=True)
        return Doctor.objects.filter(clinic=clinic, is_active=True, specialty__is_active=True).order_by("id")


class SlotListView(generics.ListAPIView):
    serializer_class = TimeSlotSerializer

    def get_queryset(self):
        expire_offers()
        refresh_all_slots_if_needed()
        clinic = get_object_or_404(Clinic, slug=self.kwargs["slug"], is_active=True)
        now = timezone.now()
        slots = TimeSlot.objects.filter(
            doctor__clinic=clinic,
            doctor__is_active=True,
            doctor__specialty__is_active=True,
            is_booked=False,
            start__gt=now,
            start__lt=now + timedelta(days=7),
        )
        doctor_id = self.request.query_params.get("doctor", "")
        if doctor_id.isdigit():
            return slots.filter(doctor_id=int(doctor_id))
        specialty = self.request.query_params.get("specialty")
        if not specialty:
            from rest_framework.exceptions import ValidationError

            raise ValidationError({"specialty": "Choose a specialty."})
        return slots.filter(doctor__specialty__code=specialty)


class DoctorDelayView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=DoctorDelaySerializer, responses=DoctorSerializer)
    def patch(self, request, pk):
        doctor = get_object_or_404(Doctor, id=pk)
        own = own_doctor_id(request.user)
        if own is not None and own != doctor.id:
            return Response({"detail": "No access."}, status=403)
        serializer = DoctorDelaySerializer(doctor, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        notify_delay(doctor)
        notify_queue(doctor)
        return Response(DoctorSerializer(doctor).data)
