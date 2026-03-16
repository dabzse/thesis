import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.cache import cache
from django.db.models import OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views.generic import DetailView, ListView, UpdateView

from .forms import CompanyProfileForm, StudentProfileForm
from .models import City, CompanyProfile, PostalCode, StudentProfile, User

CORE_HOME = "core:home"


def _get_client_ip(request):
    """
    hu: Lekéri a kliens valódi IP-jét (proxy mögött is).
    en: Retrieves the client's real IP address (even behind a proxy).
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def _handle_lockout(request, is_ajax, retry_after):
    """
    hu: Zárt fiók kezelése.
    en: Handle locked account response.
    """
    minutes = retry_after // 60
    seconds = retry_after % 60
    msg = (
        f"Túl sok sikertelen bejelentkezési kísérlet. "
        f"Próbáljon újra {minutes}:{seconds:02d} perc múlva."
    )
    if is_ajax:
        return JsonResponse(
            {
                "success": False,
                "error": msg,
                "locked": True,
                "retry_after": retry_after,
            },
            status=429,
        )
    messages.error(request, msg)
    return redirect(CORE_HOME)


def _authenticate_user(request, identifier, password):
    """
    hu: A felhasználó hitelesítése felhasználónév vagy e-mail cím alapján.
    en: Authenticate user by username or email.
    """
    if "@" in identifier:
        try:
            user_obj = User.objects.get(email__iexact=identifier)
            return authenticate(
                request,
                username=user_obj.username,
                password=password,
            )
        except User.DoesNotExist:
            return None
    return authenticate(request, username=identifier, password=password)


def _handle_successful_login(
    request, is_ajax, user, next_url, lockout_key, attempts_key
):
    """
    hu: Sikeres bejelentkezés kezelése.
    en: Handle successful login response.
    """
    cache.delete(lockout_key)
    cache.delete(attempts_key)
    login(request, user)
    safe_next = (
        next_url
        if (next_url and next_url.startswith("/") and not next_url.startswith("//"))
        else None
    )
    if safe_next:
        redirect_url = safe_next
    else:
        # hu: Minden felhasználót a főoldalra irányítunk alapértelmezés szerint
        # en: Redirect all users to the home page by default
        redirect_url = str(reverse_lazy(CORE_HOME))

    if is_ajax:
        return JsonResponse({"success": True, "redirect": redirect_url})
    return redirect(redirect_url)


def _handle_failed_login(
    request, is_ajax, attempts, max_attempts, lockout_key, attempts_key, lockout_seconds
):
    """
    hu: Sikertelen bejelentkezés kezelése.
    en: Handle failed login response.
    """
    if attempts >= max_attempts:
        unlock_at = time.time() + lockout_seconds
        cache.set(lockout_key, unlock_at, lockout_seconds)
        cache.delete(attempts_key)
        minutes = lockout_seconds // 60
        msg = f"Túl sok sikertelen kísérlet. Fiókja {minutes} percre zárolva."
        if is_ajax:
            return JsonResponse(
                {
                    "success": False,
                    "error": msg,
                    "locked": True,
                    "retry_after": lockout_seconds,
                },
                status=429,
            )
        messages.error(request, msg)
    else:
        cache.set(attempts_key, attempts, lockout_seconds)
        remaining = max_attempts - attempts
        msg = (
            f"Hibás felhasználónév/e-mail vagy jelszó. "
            f"Még {remaining} próbálkozása maradt."
        )
        if is_ajax:
            return JsonResponse(
                {
                    "success": False,
                    "error": msg,
                    "locked": False,
                    "attempts_left": remaining,
                }
            )
        messages.error(request, msg)
    return redirect(CORE_HOME)


def login_view(request):
    if request.method != "POST":
        return redirect(CORE_HOME)

    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    ip = _get_client_ip(request)
    max_attempts = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)
    lockout_seconds = getattr(settings, "LOGIN_LOCKOUT_SECONDS", 900)
    lockout_key = f"login_lockout_{ip}"
    attempts_key = f"login_attempts_{ip}"

    unlock_at = cache.get(lockout_key)
    if unlock_at:
        retry_after = max(1, int(unlock_at - time.time()))
        return _handle_lockout(request, is_ajax, retry_after)

    identifier = request.POST.get("identifier", "").strip()
    password = request.POST.get("password")
    next_url = request.POST.get("next")

    user = _authenticate_user(request, identifier, password)

    if user:
        return _handle_successful_login(
            request, is_ajax, user, next_url, lockout_key, attempts_key
        )

    attempts = cache.get(attempts_key, 0) + 1
    return _handle_failed_login(
        request,
        is_ajax,
        attempts,
        max_attempts,
        lockout_key,
        attempts_key,
        lockout_seconds,
    )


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

        # Allekérdezés a legkisebb irányítószámra
        # Subquery for the smallest postal code
        min_postal_subquery = (
            PostalCode.objects.filter(city=OuterRef("pk"))
            .order_by("code")
            .values("code")[:1]
        )

        queryset = (
            City.objects.select_related("country", "region")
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
        return (
            self.request.user.is_authenticated
            and self.request.user.user_type.code == "student"
        )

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
        return (
            self.request.user.is_authenticated
            and self.request.user.user_type.code == "company"
        )

    def get_object(self, queryset=None):
        return self.request.user.company_profile

    def form_valid(self, form):
        messages.success(self.request, "A céges profil sikeresen frissítve!")
        return super().form_valid(form)
