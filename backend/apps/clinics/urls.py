from django.urls import path

from . import staff_views, views

urlpatterns = [
    path("clinics/", views.ClinicListView.as_view()),
    path("clinics/<slug:slug>/specialties/", views.SpecialtyListView.as_view()),
    path("clinics/<slug:slug>/doctors/", views.DoctorListView.as_view()),
    path("clinics/<slug:slug>/slots/", views.SlotListView.as_view()),
    path("staff/doctors/<int:pk>/", views.DoctorDelayView.as_view()),
    path("doctors/<int:pk>/photo/", staff_views.DoctorPhotoPublicView.as_view()),
    path("staff/me/", staff_views.StaffMeView.as_view()),
    path("staff/manage/clinics/", staff_views.ClinicManageView.as_view()),
    path("staff/manage/clinics/<int:pk>/", staff_views.ClinicDetailManageView.as_view()),
    path("staff/manage/specialty-templates/", staff_views.SpecialtyTemplatesView.as_view()),
    path("staff/manage/specialties/", staff_views.SpecialtyManageView.as_view()),
    path("staff/manage/specialties/<int:pk>/", staff_views.SpecialtyDetailManageView.as_view()),
    path("staff/manage/doctors/", staff_views.DoctorManageView.as_view()),
    path("staff/manage/doctors/<int:pk>/", staff_views.DoctorDetailManageView.as_view()),
    path("staff/manage/doctors/<int:pk>/photo/", staff_views.DoctorPhotoView.as_view()),
    path("staff/manage/doctors/<int:pk>/slots/", staff_views.DoctorSlotsView.as_view()),
    path("staff/manage/doctors/<int:pk>/time-off/", staff_views.TimeOffView.as_view()),
    path("staff/manage/time-off/<int:pk>/", staff_views.TimeOffDetailView.as_view()),
    path("staff/manage/accounts/", staff_views.AccountsView.as_view()),
    path("staff/manage/accounts/<int:pk>/", staff_views.AccountDetailView.as_view()),
]
