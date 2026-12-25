from .models import AuditLog


def record(appointment, user, action, detail=""):
    name = getattr(user, "username", None) or "system"
    AuditLog.objects.create(appointment=appointment, actor=name, action=action, detail=str(detail)[:300])
