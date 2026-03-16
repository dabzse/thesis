from django.urls import path

from . import views
from .views import CityListView

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("cities/", CityListView.as_view(), name="city_list"),
    path(
        "profile/student/update/",
        views.StudentProfileUpdateView.as_view(),
        name="student_profile_edit",
    ),
    path(
        "profile/student/<str:username>/",
        views.StudentProfileDetailView.as_view(),
        name="student_profile_detail",
    ),
    path(
        "profile/company/update/",
        views.CompanyProfileUpdateView.as_view(),
        name="company_profile_edit",
    ),
]
