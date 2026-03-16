from django.urls import path

from . import views

app_name = "companies"

urlpatterns = [
    path(
        "<int:pk>/",
        views.EmployerProfileDetailView.as_view(),
        name="employer_profile_detail",
    ),
]
