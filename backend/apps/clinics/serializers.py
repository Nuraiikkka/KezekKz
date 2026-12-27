from rest_framework import serializers

from .models import Clinic, Doctor, Specialty, TimeSlot


class ClinicSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name")
    address = serializers.CharField(source="display_address")
    hours = serializers.CharField(source="display_hours")

    class Meta:
        model = Clinic
        fields = ["id", "name", "slug", "address", "phone", "hours", "map_url"]


class SpecialtySerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = ["id", "code", "name", "visit_minutes", "price"]


class DoctorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="display_name")
    specialty = serializers.CharField(source="specialty.name")
    photo_url = serializers.SerializerMethodField()

    class Meta:
        model = Doctor
        fields = ["id", "full_name", "room", "specialty", "delay_minutes", "photo_url"]

    def get_photo_url(self, doctor) -> str:
        if doctor.photo_updated is None:
            return ""
        return f"/api/doctors/{doctor.id}/photo/?v={int(doctor.photo_updated.timestamp())}"


class DoctorDelaySerializer(serializers.ModelSerializer):
    delay_minutes = serializers.IntegerField(min_value=0, max_value=240)

    class Meta:
        model = Doctor
        fields = ["delay_minutes"]


class TimeSlotSerializer(serializers.ModelSerializer):
    doctor = serializers.CharField(source="doctor.display_name")

    class Meta:
        model = TimeSlot
        fields = ["id", "doctor", "doctor_id", "start", "end"]
