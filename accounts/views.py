from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Q, OuterRef, Subquery
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import ListView

from .models import City, PostalCode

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
