from datetime import datetime, timedelta

from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers
from apps.clinics.permissions import IsClinicAdmin, IsFrontDesk, IsStaff, own_doctor_id
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clinics.lang import current_lang
from apps.clinics.models import Clinic, Doctor, TimeSlot
from apps.clinics.schedule import day_rules

from .models import ACTIVE_STATUSES, PAYABLE_STATUSES, Appointment, FamilyMember, Patient, Payment, TelegramLogin
from . import telegram
from .audit import record as record_audit
from .identity import phone_conflict
from .notify import notify_bill, notify_queue, notify_receipt
from .payments import create_payment
from .queue import get_queue, get_visit_minutes, next_queue_number
from .serializers import (
    AppointmentSerializer,
    BookingSerializer,
    EarlierSerializer,
    MoveSerializer,
    PatientInputSerializer,
    PaySerializer,
    RatingSerializer,
    StaffAppointmentSerializer,
    StaffPaySerializer,
    StaffUpdateSerializer,
)
from .waitlist import accept_offer, close_stale_visits, expire_offers, free_slot, release_offer


class AppointmentCreateView(APIView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "booking"

    @extend_schema(request=BookingSerializer, responses=AppointmentSerializer)
    def post(self, request):
        serializer = BookingSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        appointment = serializer.save()
        return Response(AppointmentSerializer(appointment).data, status=201)


class AppointmentDetailView(generics.RetrieveAPIView):
    queryset = Appointment.objects.all()
    serializer_class = AppointmentSerializer
    lookup_field = "token"

    def get(self, request, *args, **kwargs):
        expire_offers()
        return super().get(request, *args, **kwargs)


class AppointmentCancelView(APIView):
    @extend_schema(request=None, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "booked":
            return Response({"status": ["Only booked appointments can be cancelled."]}, status=400)

        appointment.status = "cancelled"
        appointment.wants_earlier = False
        appointment.save()
        if appointment.offered_slot is not None:
            release_offer(appointment)
        free_slot(appointment.slot)
        notify_queue(appointment.doctor, timezone.localtime(appointment.slot.start).date())
        return Response(AppointmentSerializer(appointment).data)


class AppointmentMoveView(APIView):
    @extend_schema(request=MoveSerializer, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "booked":
            return Response({"status": ["Only booked appointments can be moved."]}, status=400)

        serializer = MoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_slot = TimeSlot.objects.filter(id=serializer.validated_data["slot_id"]).first()
        texts = {
            "missing": {"ru": "Время не найдено.", "kk": "Уақыт табылмады.", "en": "Slot not found."},
            "same": {"ru": "Это ваше текущее время.", "kk": "Бұл сіздің қазіргі уақытыңыз.", "en": "This is your current time."},
            "taken": {"ru": "Это время уже занято. Выберите другое.", "kk": "Бұл уақыт бос емес. Басқасын таңдаңыз.", "en": "This slot is not free anymore."},
            "other": {"ru": "Это время у другого специалиста.", "kk": "Бұл уақыт басқа маманға тиесілі.", "en": "This slot is for another specialist."},
        }
        lang = current_lang()
        if new_slot is None:
            return Response({"slot_id": [texts["missing"][lang]]}, status=400)
        if new_slot.id == appointment.slot_id:
            return Response({"slot_id": [texts["same"][lang]]}, status=400)
        if new_slot.is_booked or new_slot.start < timezone.now():
            return Response({"slot_id": [texts["taken"][lang]]}, status=400)
        if new_slot.doctor.clinic_id != appointment.doctor.clinic_id or new_slot.doctor.specialty.code != appointment.doctor.specialty.code:
            return Response({"slot_id": [texts["other"][lang]]}, status=400)

        old_slot = appointment.slot
        old_doctor = appointment.doctor
        new_slot.is_booked = True
        new_slot.save()
        if appointment.offered_slot is not None:
            release_offer(appointment)

        appointment.doctor = new_slot.doctor
        appointment.slot = new_slot
        appointment.queue_number = next_queue_number(new_slot.doctor, new_slot.start)
        appointment.wants_earlier = False
        appointment.notified_soon = False
        appointment.save()
        free_slot(old_slot)

        notify_queue(old_doctor, timezone.localtime(old_slot.start).date())
        notify_queue(appointment.doctor, timezone.localtime(new_slot.start).date())
        return Response(AppointmentSerializer(appointment).data)


class AppointmentRateView(APIView):
    @extend_schema(request=RatingSerializer, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "completed":
            return Response({"status": ["You can rate a visit after it is completed."]}, status=400)

        serializer = RatingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment.rating = serializer.validated_data["rating"]
        appointment.rating_comment = serializer.validated_data.get("comment", "")
        appointment.save()
        return Response(AppointmentSerializer(appointment).data)


class AppointmentConfirmView(APIView):
    @extend_schema(request=None, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "booked":
            return Response({"status": ["Only booked appointments can be confirmed."]}, status=400)

        appointment.patient_confirmed = True
        appointment.save()
        return Response(AppointmentSerializer(appointment).data)


class AppointmentArriveView(APIView):
    @extend_schema(request=None, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "booked":
            return Response({"status": ["Only booked appointments can be checked in."]}, status=400)
        if appointment.slot.start - timezone.now() > timedelta(minutes=60):
            texts = {
                "ru": "Отметиться можно за 60 минут до приёма.",
                "kk": "Қабылдауға 60 минут қалғанда белгілеуге болады.",
                "en": "You can check in 60 minutes before your time.",
            }
            return Response({"status": [texts[current_lang()]]}, status=400)

        appointment.status = "checked_in"
        appointment.patient_confirmed = True
        appointment.save()
        return Response(AppointmentSerializer(appointment).data)


SENSITIVE_SPECIALTIES = ["proctologist", "gynecologist", "urologist"]


class BoardView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, slug):
        clinic = get_object_or_404(Clinic, slug=slug, is_active=True)
        today = timezone.localdate()

        rows = []
        for doctor in Doctor.objects.filter(clinic=clinic, is_active=True, specialty__is_active=True).select_related("specialty"):
            queue = list(get_queue(doctor, today))
            serving = [item.queue_number for item in queue if item.status == "in_progress"]
            waiting = [item.queue_number for item in queue if item.status != "in_progress"]
            sensitive = doctor.specialty.code in SENSITIVE_SPECIALTIES
            day_start = timezone.make_aware(datetime.combine(today, datetime.min.time()))
            todays = doctor.slots.filter(start__gte=day_start, start__lt=day_start + timedelta(days=1))
            upcoming = doctor.slots.filter(start__gte=day_start + timedelta(days=1)).order_by("start").first()
            rows.append(
                {
                    "open_today": todays.exists(),
                    "next_open": upcoming.start if upcoming else None,
                    "doctor": "" if sensitive else doctor.display_name,
                    "specialty": "" if sensitive else doctor.specialty.name,
                    "specialty_code": "" if sensitive else doctor.specialty.code,
                    "sensitive": sensitive,
                    "room": doctor.room,
                    "delay_minutes": doctor.delay_minutes,
                    "now_serving": serving[0] if serving else None,
                    "next": waiting[:4],
                    "waiting": len(waiting),
                }
            )
        return Response(rows)


def parse_range(request):
    raw_from = request.query_params.get("date_from")
    raw_to = request.query_params.get("date_to")
    if not raw_from and not raw_to:
        return None, None
    try:
        date_from = datetime.strptime(raw_from or raw_to, "%Y-%m-%d").date()
        date_to = datetime.strptime(raw_to or raw_from, "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError({"date_from": ["Dates must look like 2026-12-31."]})
    if date_to < date_from:
        date_from, date_to = date_to, date_from
    if (date_to - date_from).days > 366:
        raise ValidationError({"date_to": ["The period cannot be longer than one year."]})
    return date_from, date_to


def visit_queryset(request):
    close_stale_visits()
    date_from, date_to = parse_range(request)
    if date_from is None:
        date_from = date_to = timezone.localdate()

    qs = Appointment.objects.filter(slot__start__date__gte=date_from, slot__start__date__lte=date_to).select_related(
        "patient", "doctor", "slot", "doctor__specialty"
    )
    doctor = request.query_params.get("doctor")
    if doctor and doctor != "all":
        qs = qs.filter(doctor_id=doctor)
    clinic = request.query_params.get("clinic")
    if clinic and clinic != "all":
        qs = qs.filter(doctor__clinic_id=clinic)
    status = request.query_params.get("status")
    if status == "active":
        qs = qs.filter(status__in=ACTIVE_STATUSES)
    elif status and status != "all":
        qs = qs.filter(status=status)
    query = (request.query_params.get("q") or "").strip()
    if query:
        qs = qs.filter(Q(patient__full_name__icontains=query) | Q(patient__phone__icontains=query) | Q(family_member__full_name__icontains=query))
    qs = qs.order_by("slot__start", "id")
    return qs, date_from, date_to


class StaffVisitsView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=dict)
    def get(self, request):
        qs, date_from, date_to = visit_queryset(request)

        paid = Payment.objects.filter(appointment__in=qs, status="paid").aggregate(total=Sum("amount"))["total"] or 0
        summary = {
            "total": qs.count(),
            "patients": qs.values("patient_id").distinct().count(),
            "active": qs.filter(status__in=ACTIVE_STATUSES).count(),
            "completed": qs.filter(status="completed").count(),
            "no_show": qs.filter(status="no_show").count(),
            "cancelled": qs.filter(status="cancelled").count(),
            "billed": qs.filter(status="completed", final_price__isnull=False).count(),
            "revenue": paid,
        }

        try:
            page_size = min(max(int(request.query_params.get("page_size", 20)), 5), 100)
            page = max(int(request.query_params.get("page", 1)), 1)
        except ValueError:
            raise ValidationError({"page": ["Page numbers must be whole numbers."]})
        pages = max((summary["total"] + page_size - 1) // page_size, 1)
        page = min(page, pages)
        items = qs[(page - 1) * page_size : page * page_size]
        return Response(
            {
                "date_from": date_from,
                "date_to": date_to,
                "page": page,
                "pages": pages,
                "page_size": page_size,
                "count": summary["total"],
                "summary": summary,
                "results": StaffAppointmentSerializer(items, many=True).data,
            }
        )


class StaffVisitsExportView(APIView):
    permission_classes = [IsFrontDesk]

    @extend_schema(responses=None)
    def get(self, request):
        import csv

        from django.http import HttpResponse

        qs, date_from, date_to = visit_queryset(request)
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="visits-{date_from}-{date_to}.csv"'
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";")
        writer.writerow(["Дата", "Время", "Врач", "Специальность", "Пациент", "Для кого", "Телефон", "Статус", "Срочность", "Сумма, ₸", "Оплата"])
        for item in qs.select_related("family_member"):
            payment = Payment.objects.filter(appointment=item).first()
            local = timezone.localtime(item.slot.start)
            writer.writerow(
                [
                    local.date().isoformat(),
                    local.strftime("%H:%M"),
                    item.doctor.display_name,
                    item.doctor.specialty.name,
                    item.patient.full_name,
                    item.family_member.full_name if item.family_member else "",
                    item.patient.phone,
                    item.status,
                    item.urgency,
                    item.final_price if item.final_price is not None else "",
                    payment.status if payment else "",
                ]
            )
        return response


class StaffStatsView(APIView):
    permission_classes = [IsClinicAdmin]

    @extend_schema(responses=dict)
    def get(self, request):
        date_from, date_to = parse_range(request)
        if date_from is not None:
            days = (date_to - date_from).days + 1
            appointments = Appointment.objects.filter(slot__start__date__gte=date_from, slot__start__date__lte=date_to)
        else:
            days = int(request.query_params.get("days", 30))
            since = timezone.now() - timedelta(days=days)
            appointments = Appointment.objects.filter(slot__start__gte=since, slot__start__lte=timezone.now() + timedelta(days=1))

        total = appointments.count()
        completed = appointments.filter(status="completed")
        no_shows = appointments.filter(status="no_show").count()
        cancelled = appointments.filter(status="cancelled").count()
        finished = completed.count() + no_shows
        rating = appointments.filter(rating__isnull=False).aggregate(avg=Avg("rating"), count=Count("id"))

        delays = []
        for item in completed.filter(started_at__isnull=False).select_related("slot"):
            late = (item.started_at - item.slot.start).total_seconds() / 60
            if late <= 180:
                delays.append(max(0, late))

        by_doctor = []
        for doctor in Doctor.objects.all().select_related("specialty"):
            done = completed.filter(doctor=doctor)
            visit_minutes, real = get_visit_minutes(doctor)
            avg_rating = done.filter(rating__isnull=False).aggregate(avg=Avg("rating"))["avg"]
            by_doctor.append(
                {
                    "doctor": doctor.display_name,
                    "specialty": doctor.specialty.name,
                    "completed": done.count(),
                    "visit_minutes": visit_minutes,
                    "real_data": real,
                    "rating": round(avg_rating, 1) if avg_rating else None,
                }
            )

        hours = {}
        for item in appointments.exclude(status="cancelled").select_related("slot"):
            hour = timezone.localtime(item.slot.start).hour
            hours[hour] = hours.get(hour, 0) + 1

        paid = Payment.objects.filter(appointment__in=appointments, status="paid")
        methods = {}
        for item in paid:
            methods[item.method] = methods.get(item.method, 0) + item.amount
        comments = [
            {"rating": item.rating, "comment": item.rating_comment, "doctor": item.doctor.display_name}
            for item in appointments.exclude(rating_comment="").order_by("-finished_at")[:5]
        ]

        return Response(
            {
                "days": days,
                "revenue": sum(methods.values()),
                "by_method": [{"method": key, "amount": value} for key, value in methods.items()],
                "comments": comments,
                "total": total,
                "completed": completed.count(),
                "cancelled": cancelled,
                "no_show": no_shows,
                "no_show_rate": round(no_shows * 100 / finished) if finished else 0,
                "avg_rating": round(rating["avg"], 1) if rating["avg"] else None,
                "rating_count": rating["count"],
                "avg_delay_minutes": round(sum(delays) / len(delays)) if delays else 0,
                "by_doctor": by_doctor,
                "by_hour": [{"hour": hour, "count": hours[hour]} for hour in sorted(hours)],
            }
        )


class AppointmentEarlierView(APIView):
    @extend_schema(request=EarlierSerializer, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status != "booked":
            return Response({"status": ["Only booked appointments can ask for an earlier time."]}, status=400)

        serializer = EarlierSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appointment.wants_earlier = serializer.validated_data["wants"]
        appointment.save()
        if appointment.offered_slot is not None and not appointment.wants_earlier:
            release_offer(appointment)
        return Response(AppointmentSerializer(appointment).data)


class AppointmentOfferView(APIView):
    accept = True

    @extend_schema(request=None, responses=AppointmentSerializer)
    def post(self, request, token):
        expire_offers()
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.offered_slot is None:
            return Response({"offer": ["There is no offer or it has expired."]}, status=400)

        if self.accept:
            appointment = accept_offer(appointment)
            notify_queue(appointment.doctor, timezone.localtime(appointment.slot.start).date())
        else:
            appointment.wants_earlier = False
            release_offer(appointment)
        return Response(AppointmentSerializer(appointment).data)


class AppointmentDeclineView(AppointmentOfferView):
    accept = False


class AppointmentPayView(APIView):
    @extend_schema(request=PaySerializer, responses=AppointmentSerializer)
    def post(self, request, token):
        appointment = get_object_or_404(Appointment, token=token)
        if appointment.status not in PAYABLE_STATUSES or appointment.final_price is None:
            return Response({"status": ["You can pay after the doctor finishes the visit and sets the price."]}, status=400)
        if Payment.objects.filter(appointment=appointment).exists():
            return Response({"payment": ["This visit is already paid or waiting for payment."]}, status=400)

        serializer = PaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        create_payment(appointment, data["method"], data.get("card_number", ""), data.get("iin", ""))
        appointment.refresh_from_db()
        notify_receipt(appointment)
        return Response(AppointmentSerializer(appointment).data)


class StaffPayView(APIView):
    permission_classes = [IsFrontDesk]

    @extend_schema(request=StaffPaySerializer, responses=StaffAppointmentSerializer)
    def post(self, request, pk):
        appointment = get_object_or_404(Appointment, id=pk)
        if appointment.status not in PAYABLE_STATUSES or appointment.final_price is None:
            return Response({"status": ["Finish the visit and set the price first."]}, status=400)
        if Payment.objects.filter(appointment=appointment).exists():
            return Response({"payment": ["This visit already has a payment."]}, status=400)

        serializer = StaffPaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        create_payment(appointment, data["method"], iin=data.get("iin", ""), cashier=True)
        Payment.objects.filter(appointment=appointment).update(confirmed_by=request.user.username)
        appointment.refresh_from_db()
        notify_receipt(appointment)
        return Response(StaffAppointmentSerializer(appointment).data)


class StaffMarkPaidView(APIView):
    permission_classes = [IsFrontDesk]

    @extend_schema(request=None, responses=StaffAppointmentSerializer)
    def post(self, request, pk):
        appointment = get_object_or_404(Appointment, id=pk)
        payment = get_object_or_404(Payment, appointment=appointment)
        if payment.status == "paid":
            return Response({"payment": ["This payment is already confirmed."]}, status=400)
        number = (request.data.get("receipt_number") or "").strip().upper()
        if number and number != payment.receipt_number.upper():
            return Response({"receipt_number": ["The receipt number does not match this visit."]}, status=400)
        payment.status = "paid"
        payment.paid_at = timezone.now()
        payment.confirmed_by = request.user.username
        payment.save()
        notify_receipt(appointment)
        return Response(StaffAppointmentSerializer(appointment).data)


class StaffPendingPaymentsView(APIView):
    permission_classes = [IsFrontDesk]

    @extend_schema(responses=StaffAppointmentSerializer(many=True))
    def get(self, request):
        appointments = Appointment.objects.filter(payment__status="pending").select_related("payment", "patient", "doctor")
        query = (request.query_params.get("q") or "").strip()
        if query:
            appointments = appointments.filter(
                Q(payment__receipt_number__icontains=query) | Q(patient__full_name__icontains=query) | Q(patient__phone__icontains=query)
            )
        return Response(StaffAppointmentSerializer(appointments.order_by("payment__created_at"), many=True).data)


class RecommendView(APIView):
    @extend_schema(responses=dict)
    def get(self, request, slug):
        expire_offers()
        clinic = get_object_or_404(Clinic, slug=slug, is_active=True)
        now = timezone.now()

        rows = []
        for doctor in Doctor.objects.filter(clinic=clinic, is_active=True, specialty__is_active=True, specialty__code=request.query_params.get("specialty")):
            slot = doctor.slots.filter(is_booked=False, start__gt=now).first()
            if slot is None:
                continue
            visit_minutes, real = get_visit_minutes(doctor)
            ready = max(0, int((slot.start - now).total_seconds() // 60)) + doctor.delay_minutes
            rows.append(
                {
                    "doctor_id": doctor.id,
                    "doctor": doctor.display_name,
                    "photo_url": f"/api/doctors/{doctor.id}/photo/?v={int(doctor.photo_updated.timestamp())}" if doctor.photo_updated else "",
                    "room": doctor.room,
                    "delay_minutes": doctor.delay_minutes,
                    "visit_minutes": visit_minutes,
                    "real_data": real,
                    "slot_id": slot.id,
                    "slot_start": slot.start,
                    "ready_in_minutes": ready,
                }
            )
        rows.sort(key=lambda row: row["ready_in_minutes"])
        return Response(rows)


class ConfigView(APIView):
    @extend_schema(responses=dict)
    def get(self, request):
        return Response({"telegram_bot": settings.TELEGRAM_BOT_USERNAME or None})


class TelegramWebhookView(APIView):
    @extend_schema(request=dict, responses=dict)
    def post(self, request, secret):
        if secret != settings.TELEGRAM_WEBHOOK_SECRET:
            return Response(status=403)

        message = request.data.get("message") or {}
        text = message.get("text", "")
        chat_id = str((message.get("chat") or {}).get("id", ""))
        contact = message.get("contact")

        if contact and chat_id:
            self.finish_login(message, chat_id, contact)
        elif text.startswith("/start login_") and chat_id:
            self.ask_for_contact(chat_id, text.split("login_", 1)[1].strip())
        elif text.startswith("/start") and chat_id:
            parts = text.split()
            appointment = None
            if len(parts) > 1:
                try:
                    appointment = Appointment.objects.filter(token=parts[1]).first()
                except Exception:
                    appointment = None

            if appointment is not None:
                appointment.patient.telegram_chat_id = chat_id
                appointment.patient.save()
                reply = f"Готово! Буду писать вам про очередь. Номер {appointment.queue_number}, кабинет {appointment.doctor.room}."
            else:
                reply = f"Здравствуйте! Это бот KezekKz. Чтобы войти в профиль или получать сообщения об очереди, откройте сайт {settings.FRONTEND_URL} и нажмите «Войти через Telegram» или «Подключить Telegram»."
            telegram.send_message(chat_id, reply)
        return Response({"ok": True})

    def ask_for_contact(self, chat_id, nonce):
        login = TelegramLogin.objects.filter(nonce=nonce).first()
        if login is None:
            telegram.send_message(chat_id, "Ссылка устарела. Вернитесь на сайт и начните вход заново.")
            return
        login.chat_id = chat_id
        login.save()
        keyboard = {
            "keyboard": [[{"text": "Поделиться номером", "request_contact": True}]],
            "resize_keyboard": True,
            "one_time_keyboard": True,
        }
        telegram.send_message(chat_id, "Чтобы войти в профиль, поделитесь своим номером телефона кнопкой ниже.", keyboard)

    def finish_login(self, message, chat_id, contact):
        sender = (message.get("from") or {}).get("id")
        if contact.get("user_id") != sender:
            telegram.send_message(chat_id, "Нужно поделиться своим номером, а не чужим.")
            return

        digits = "".join(char for char in str(contact.get("phone_number", "")) if char.isdigit())
        if len(digits) == 11 and digits.startswith("8"):
            digits = "7" + digits[1:]
        phone = "+" + digits
        login = (
            TelegramLogin.objects.filter(chat_id=chat_id, patient__isnull=True)
            .filter(created_at__gte=timezone.now() - timedelta(minutes=10))
            .order_by("-created_at")
            .first()
        )
        if login is None or len(phone) != 12 or not phone.startswith("+7"):
            telegram.send_message(chat_id, "Не получилось войти. Вернитесь на сайт и начните заново.")
            return

        name = f"{contact.get('first_name', '')} {contact.get('last_name', '')}".strip() or "Patient"
        patient, created = Patient.objects.get_or_create(phone=phone, defaults={"full_name": name})
        patient.telegram_chat_id = chat_id
        patient.save()
        login.patient = patient
        login.save()
        telegram.send_message(chat_id, "Готово! Вернитесь на сайт, вход выполнен.", {"remove_keyboard": True})


class StaffQueueView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=StaffAppointmentSerializer(many=True))
    def get(self, request):
        own = own_doctor_id(request.user)
        close_stale_visits()

        date = request.query_params.get("date")
        if date:
            day = datetime.strptime(date, "%Y-%m-%d").date()
        else:
            day = timezone.localdate()

        if own is None and request.query_params.get("doctor") == "all":
            doctors = Doctor.objects.filter(is_active=True).order_by("full_name")
        else:
            doctors = [get_object_or_404(Doctor, id=own if own is not None else request.query_params.get("doctor"))]

        appointments = []
        for doctor in doctors:
            finished = Appointment.objects.filter(doctor=doctor, slot__start__date=day, status="completed").order_by("slot__start")
            missed = Appointment.objects.filter(doctor=doctor, slot__start__date=day, status="no_show").order_by("slot__start")
            appointments += list(get_queue(doctor, day)) + list(finished) + list(missed)
        if len(doctors) > 1:
            order = {"urgent": 0, "priority": 1, "routine": 2}
            done = {"completed": 1, "no_show": 2}
            appointments.sort(key=lambda a: (done.get(a.status, 0), order.get(a.urgency, 2), a.slot.start))
        return Response(StaffAppointmentSerializer(appointments, many=True).data)


MAX_PRICE = 500000

STAFF_TEXTS = {
    "future": {"ru": "Приём назначен на другой день, начать его сейчас нельзя.", "kk": "Қабылдау басқа күнге тағайындалған, қазір бастауға болмайды.", "en": "This visit is booked for a later day and cannot be started now."},
    "noshow": {"ru": "Отметить «не пришёл» можно только после начала приёма.", "kk": "«Келмеді» деп қабылдау басталғаннан кейін ғана белгілеуге болады.", "en": "You can mark a no-show only after the visit time has started."},
    "restore": {"ru": "Вернуть в очередь нельзя: время уже занято или прошло.", "kk": "Кезекке қайтару мүмкін емес: уақыт бос емес немесе өтіп кеткен.", "en": "Cannot restore: the time is taken or has passed."},
    "price": {"ru": "Сумма должна быть от 0 до 500 000 ₸.", "kk": "Сома 0-ден 500 000 ₸-ға дейін болуы керек.", "en": "The amount must be between 0 and 500,000 ₸."},
    "busy": {"ru": "У этого врача уже есть пациент на приёме. Сначала завершите его приём.", "kk": "Бұл дәрігерде қабылдауда пациент бар. Алдымен оның қабылдауын аяқтаңыз.", "en": "This doctor already has a patient in progress. Finish that visit first."},
    "nocancel": {"ru": "Отменить можно только запись, которая ещё не началась.", "kk": "Тек басталмаған жазылуды болдырмауға болады.", "en": "Only an appointment that has not started can be cancelled."},
    "notstarted": {"ru": "Сначала нажмите «Начать», потом «Готово».", "kk": "Алдымен «Бастау», кейін «Дайын» түймесін басыңыз.", "en": "Press Start first, then Done."},
    "undopaid": {"ru": "Нельзя отменить «Готово»: по этому визиту уже есть оплата.", "kk": "«Дайын» белгісін болдырмау мүмкін емес: бұл визит бойынша төлем бар.", "en": "Cannot undo Done: this visit already has a payment."},
    "forbidden": {"ru": "У вас нет доступа к этому пациенту.", "kk": "Бұл пациентке қолжетімділігіңіз жоқ.", "en": "You do not have access to this patient."},
    "nothingtovoid": {"ru": "Нет неоплаченного счёта для отмены.", "kk": "Бас тартылатын төленбеген шот жоқ.", "en": "There is no unpaid bill to cancel."},
}


def staff_text(key):
    return STAFF_TEXTS[key][current_lang()]


def blocked_for_doctor(user, doctor_id):
    own = own_doctor_id(user)
    return own is not None and own != doctor_id


class StaffAppointmentUpdateView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=StaffUpdateSerializer, responses=StaffAppointmentSerializer)
    def patch(self, request, pk):
        appointment = get_object_or_404(Appointment, id=pk)
        if blocked_for_doctor(request.user, appointment.doctor_id):
            return Response({"detail": [staff_text("forbidden")]}, status=403)
        serializer = StaffUpdateSerializer(appointment, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        old_status = appointment.status
        new_status = serializer.validated_data.get("status", appointment.status)
        new_price = serializer.validated_data.get("final_price")
        now = timezone.now()
        if new_price is not None and (new_price < 0 or new_price > MAX_PRICE):
            return Response({"final_price": [staff_text("price")]}, status=400)
        if new_price is not None and new_status != "completed":
            return Response({"final_price": ["Set the price after the visit is completed."]}, status=400)
        if new_price is not None and Payment.objects.filter(appointment=appointment).exists():
            return Response({"final_price": ["This visit is already paid."]}, status=400)
        if new_status in ("in_progress", "completed") and appointment.slot.start - now > timedelta(hours=12):
            return Response({"status": [staff_text("future")]}, status=400)
        if new_status == "in_progress" and old_status != "in_progress":
            busy = Appointment.objects.filter(doctor=appointment.doctor, status="in_progress").exclude(id=appointment.id).exists()
            if busy:
                return Response({"status": [staff_text("busy")]}, status=400)
        reopening = old_status == "completed" and new_status == "in_progress"
        if reopening and Payment.objects.filter(appointment=appointment).exists():
            return Response({"status": [staff_text("undopaid")]}, status=400)
        if new_status == "completed" and old_status != "completed" and old_status != "in_progress":
            return Response({"status": [staff_text("notstarted")]}, status=400)
        if new_status == "cancelled" and old_status not in ("booked", "checked_in", "cancelled"):
            return Response({"status": [staff_text("nocancel")]}, status=400)
        if new_status == "no_show" and old_status != "no_show" and appointment.slot.start - now > timedelta(minutes=15):
            return Response({"status": [staff_text("noshow")]}, status=400)
        restoring = old_status == "no_show" and new_status == "booked"
        if restoring:
            slot = appointment.slot
            taken = Appointment.objects.filter(slot=slot, status__in=ACTIVE_STATUSES).exclude(id=appointment.id).exists()
            if taken or slot.start < now - timedelta(hours=3):
                return Response({"status": [staff_text("restore")]}, status=400)
        appointment = serializer.save()

        status = request.data.get("status")
        if status == "in_progress" and appointment.started_at is None:
            appointment.started_at = now
        if status == "completed":
            if appointment.started_at is None:
                appointment.started_at = now
            appointment.finished_at = now
        if reopening:
            appointment.finished_at = None
            appointment.final_price = None
        if restoring:
            appointment.slot.is_booked = True
            appointment.slot.save()
            appointment.started_at = None
            appointment.finished_at = None
        appointment.save()

        if "urgency" in request.data:
            appointment.urgency_confirmed = True
            appointment.save()

        if appointment.status in ["cancelled", "no_show"]:
            free_slot(appointment.slot)

        if "final_price" in request.data and appointment.final_price is not None:
            notify_bill(appointment)
            record_audit(appointment, request.user, "bill", f"{appointment.final_price} ₸")
        if appointment.status != old_status:
            record_audit(appointment, request.user, "restore" if restoring or reopening else "status", f"{old_status} → {appointment.status}")
        if "urgency" in request.data:
            record_audit(appointment, request.user, "urgency", appointment.urgency)

        notify_queue(appointment.doctor, timezone.localtime(appointment.slot.start).date())

        return Response(StaffAppointmentSerializer(appointment).data)


class StaffVoidBillView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(request=None, responses=StaffAppointmentSerializer)
    def post(self, request, pk):
        appointment = get_object_or_404(Appointment, id=pk)
        if blocked_for_doctor(request.user, appointment.doctor_id):
            return Response({"detail": [staff_text("forbidden")]}, status=403)
        if appointment.final_price is None or Payment.objects.filter(appointment=appointment).exists():
            return Response({"detail": [staff_text("nothingtovoid")]}, status=400)
        old = appointment.final_price
        appointment.final_price = None
        appointment.save()
        record_audit(appointment, request.user, "void_bill", f"{old} ₸")
        return Response(StaffAppointmentSerializer(appointment).data)


class StaffAuditView(APIView):
    permission_classes = [IsStaff]

    @extend_schema(responses=dict)
    def get(self, request, pk):
        appointment = get_object_or_404(Appointment, id=pk)
        if blocked_for_doctor(request.user, appointment.doctor_id):
            return Response({"detail": [staff_text("forbidden")]}, status=403)
        rows = appointment.audit.all()[:50]
        return Response([{"actor": r.actor, "action": r.action, "detail": r.detail, "at": r.created_at} for r in rows])


class WalkInSerializer(PatientInputSerializer):
    same_person = serializers.BooleanField(required=False, allow_null=True, default=None)
    relation = serializers.ChoiceField(choices=["child", "parent", "spouse", "other"], required=False, default="other")
    doctor = serializers.IntegerField()
    urgency = serializers.ChoiceField(choices=["routine", "priority", "urgent"], default="routine")
    slot_id = serializers.IntegerField(required=False, allow_null=True)


class StaffWalkInView(APIView):
    permission_classes = [IsFrontDesk]

    def book_for_later(self, request, data, doctor):
        from .serializers import booking_rule_error

        slot = TimeSlot.objects.filter(id=data["slot_id"], doctor=doctor, is_booked=False, start__gt=timezone.now()).first()
        if slot is None:
            texts = {
                "ru": "Это время недоступно. Выберите другое.",
                "kk": "Бұл уақыт қолжетімсіз. Басқасын таңдаңыз.",
                "en": "This time is not available. Choose another.",
            }
            return Response({"slot_id": [texts[current_lang()]]}, status=400)
        conflict, mode = phone_conflict(data["phone"], data["full_name"], data.get("same_person"), staff=True)
        if conflict:
            return Response(conflict, status=400)
        patient, _ = Patient.objects.get_or_create(phone=data["phone"], defaults={"full_name": data["full_name"]})
        member = None
        if mode == "other":
            member = patient.family.filter(full_name__iexact=data["full_name"]).first()
        if mode != "other" or member is not None:
            rule = booking_rule_error(patient, member, slot)
            if rule:
                return Response(rule, status=400)
        if mode == "other" and member is None:
            member = FamilyMember.objects.create(patient=patient, full_name=data["full_name"], relation=data.get("relation", "other"))
        appointment = Appointment.objects.create(
            patient=patient,
            family_member=member,
            doctor=doctor,
            slot=slot,
            urgency=data["urgency"],
            urgency_confirmed=True,
            status="booked",
            queue_number=next_queue_number(doctor, slot.start),
        )
        slot.is_booked = True
        slot.save()
        record_audit(appointment, request.user, "booked_by_staff", patient.full_name)
        notify_queue(doctor, timezone.localtime(slot.start).date())
        return Response(StaffAppointmentSerializer(appointment).data, status=201)

    @extend_schema(request=WalkInSerializer, responses=StaffAppointmentSerializer)
    def post(self, request):
        serializer = WalkInSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        doctor = get_object_or_404(Doctor, id=data["doctor"], is_active=True, specialty__is_active=True)

        if data.get("slot_id"):
            return self.book_for_later(request, data, doctor)

        now = timezone.now().replace(second=0, microsecond=0)
        day = timezone.localdate(now)
        rule = day_rules(doctor).get(day.weekday())
        local_now = timezone.localtime(now)
        minutes_now = local_now.hour * 60 + local_now.minute
        off_today = doctor.time_off.filter(date_from__lte=day, date_to__gte=day, start_time__isnull=True).exists()
        if rule is None or off_today or minutes_now >= rule[1].hour * 60 + rule[1].minute:
            texts = {
                "ru": "Этот врач сегодня не принимает или приём уже закончился.",
                "kk": "Бұл дәрігер бүгін қабылдамайды немесе қабылдау аяқталды.",
                "en": "This doctor is not seeing patients today or the day is over.",
            }
            return Response({"doctor": [texts[current_lang()]]}, status=400)
        step = timedelta(minutes=doctor.specialty.visit_minutes)
        start = now
        for item in get_queue(doctor, day):
            if item.slot.end > start:
                start = item.slot.end
        while TimeSlot.objects.filter(doctor=doctor, start=start).exists():
            start += timedelta(minutes=1)

        conflict, mode = phone_conflict(data["phone"], data["full_name"], data.get("same_person"), staff=True)
        if conflict:
            return Response(conflict, status=400)
        patient, _ = Patient.objects.get_or_create(phone=data["phone"], defaults={"full_name": data["full_name"]})
        member = None
        if mode == "other":
            member = patient.family.filter(full_name__iexact=data["full_name"]).first() or FamilyMember.objects.create(
                patient=patient, full_name=data["full_name"], relation=data.get("relation", "other")
            )
        slot = TimeSlot.objects.create(doctor=doctor, start=start, end=start + step, is_booked=True)
        appointment = Appointment.objects.create(
            patient=patient,
            family_member=member,
            doctor=doctor,
            slot=slot,
            urgency=data["urgency"],
            urgency_confirmed=True,
            status="checked_in",
            patient_confirmed=False,
            queue_number=next_queue_number(doctor, start),
        )
        record_audit(appointment, request.user, "walk_in", patient.full_name)
        notify_queue(doctor, day)
        return Response(StaffAppointmentSerializer(appointment).data, status=201)
