from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q, OuterRef, Subquery
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy
from django.views.generic import ListView, UpdateView, DetailView

from .models import City, PostalCode, StudentProfile, CompanyProfile
from .forms import StudentProfileForm, CompanyProfileForm

CORE_HOME = "core:home"

# Create your views here.

def login_view(request):
    if request.method != "POST":
        return redirect(CORE_HOME)

    identifier = request.POST.get("identifier", "").strip()
    password = request.POST.get("password")
    next_url = request.POST.get("next")

    user = None

    # e-mail formátum?
    if "@" in identifier:
        try:
            user_obj = User.objects.get(email__iexact=identifier)
            user = authenticate(
                request,
                username=user_obj.username,
                password=password
            )
        except User.DoesNotExist:
            pass
    else:
        user = authenticate(
            request,
            username=identifier,
            password=password
        )

    if user:
        login(request, user)
        return redirect(next_url or CORE_HOME)

    messages.error(request, "Hibás felhasználónév/e-mail vagy jelszó.")
    return redirect(CORE_HOME)


def logout_view(request):
    logout(request)
    return redirect(CORE_HOME)


class CityListView(ListView):
    model = City
    template_name = "accounts/city_list.html"
    context_object_name = "cities"
    paginate_by = 25

    def get_queryset(self):
        query = self.request.GET.get("q", "").strip()

        # Subquery a legkisebb irányítószámra
        min_postal_subquery = (
            PostalCode.objects
            .filter(city=OuterRef("pk"))
            .order_by("code")
            .values("code")[:1]
        )

        queryset = (
            City.objects
            .select_related("country", "region")
            .prefetch_related("postal_codes")
            .annotate(min_postal_code=Subquery(min_postal_subquery))
        )

        if query:
            queryset = queryset.filter(
                Q(name__icontains=query)
                | Q(region__name__icontains=query)
                | Q(country__name__icontains=query)
                | Q(postal_codes__code__icontains=query)
            ).distinct()

        return queryset.order_by("min_postal_code")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["query"] = self.request.GET.get("q", "").strip()
        return context

class StudentProfileUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = StudentProfile
    form_class = StudentProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy(CORE_HOME)  # Ideiglenesen a főoldalra visz

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'student'

    def get_object(self, queryset=None):
        return self.request.user.student_profile

    def form_valid(self, form):
        messages.success(self.request, "A hallgatói profil sikeresen frissítve!")
        return super().form_valid(form)

class StudentProfileDetailView(LoginRequiredMixin, DetailView):
    model = StudentProfile
    template_name = "accounts/student_profile_detail.html"
    context_object_name = "profile"

    def get_object(self, queryset=None):
        username = self.kwargs.get("username")
        return get_object_or_404(StudentProfile, user__username=username)

class CompanyProfileUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = CompanyProfile
    form_class = CompanyProfileForm
    template_name = "accounts/profile_form.html"
    success_url = reverse_lazy("core:home")

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'company'

    def get_object(self, queryset=None):
        return self.request.user.company_profile

    def form_valid(self, form):
        messages.success(self.request, "A céges profil sikeresen frissítve!")
        return super().form_valid(form)
