from rest_framework.permissions import BasePermission


def role_of(user):
    profile = getattr(user, "staff_profile", None)
    return profile.role if profile else "admin"


class IsStaff(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_staff)


class IsClinicAdmin(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_staff and role_of(user) == "admin")
