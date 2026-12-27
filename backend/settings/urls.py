from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.throttling import ScopedRateThrottle


class LoginView(ObtainAuthToken):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        from rest_framework.authtoken.models import Token
        from apps.clinics.permissions import role_of

        token = Token.objects.get(key=response.data["token"])
        response.data["role"] = role_of(token.user)
        response.data["username"] = token.user.username
        return response


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/token/", LoginView.as_view()),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
    path("api/", include("apps.clinics.urls")),
    path("api/", include("apps.intake.urls")),
    path("api/", include("apps.appointments.urls")),
]


def api_not_found(request, exception=None):
    from django.http import JsonResponse

    if request.path.startswith("/api/"):
        return JsonResponse({"detail": "Not found."}, status=404)
    from django.views.defaults import page_not_found

    return page_not_found(request, exception)


handler404 = api_not_found
