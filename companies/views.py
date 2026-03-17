from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import OuterRef, Q, Subquery
from django.views.generic import ListView

from accounts.models import CompanyProfile
from internships.models import (
    IT_JOB_KEYWORDS,
    IT_PROGRAM_KEYWORDS,
    Application,
    JobOffer,
)


class EmployerProfileDetailView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """
    Diákok és koordinátorok számára publikus cégprofil nézet,
    ami megjeleníti a cég adatait és az aktív álláshirdetéseit.
    ListView-t használunk a hirdetések miatt, a cég adatot context-ben adjuk át.
    """

    def test_func(self):
        """Engedélyezi a hozzáférést diákoknak és koordinátoroknak"""
        return self.request.user.is_authenticated and self.request.user.user_type.code in [
            "student",
            "coordinator",
        ]

    model = JobOffer
    template_name = "companies/employer_profile_detail.html"
    context_object_name = "active_jobs"

    def get_queryset(self):
        company_id = self.kwargs.get("pk")
        user = self.request.user

        # Alap szűrő: aktív és jóváhagyott hirdetések
        # Base filter: active and approved advertisements
        base_filter = Q(company_id=company_id, is_active=True, is_approved=True)

        if user.is_authenticated:
            if user.user_type.code == "coordinator" or user.is_superuser:
                # Koordinátorok és adminok az összes jóváhagyott pozíciót láthatják a cégnél
                # Coordinators and admins can see all approved positions at the company
                base_filter = Q(company_id=company_id, is_approved=True)
            elif hasattr(user, "student_profile"):
                # Hallgató látja az aktívat, VAGY amire elfogadták (akár inaktívat is)
                # Student sees the active one OR one they've been accepted to (even if inactive)
                base_filter = Q(company_id=company_id, is_active=True, is_approved=True) | Q(
                    company_id=company_id,
                    applications__student=user.student_profile,
                    applications__status=Application.StatusChoices.ACCEPTED,
                )

        queryset = (
            JobOffer.objects.filter(base_filter)
            .select_related("postal_code", "postal_code__city")
            .distinct()
            .order_by("-created_at")
        )

        # Matchmaking szűrés diákoknak (ahogy a böngésző oldalon is van)
        # Matchmaking filtering for students (as on the browser page)
        if user.is_authenticated and hasattr(user, "student_profile"):
            student_program = user.student_profile.study_program.name.lower()
            is_it_student = any(kw in student_program for kw in IT_PROGRAM_KEYWORDS)

            it_filter = Q()
            for kw in IT_JOB_KEYWORDS:
                it_filter |= Q(title__icontains=kw)

            if is_it_student:
                # IT szakos csak IT munkákat lát VAGY amire már elfogadták
                # IT specialized students see IT jobs OR those where they are already accepted
                queryset = queryset.filter(
                    it_filter
                    | Q(
                        applications__student=user.student_profile,
                        applications__status=Application.StatusChoices.ACCEPTED,
                    )
                ).distinct()
            else:
                # Nem IT szakos nem lát IT munkákat, KIVÉVE amire már elfogadták
                # Non-IT specialists do not see IT jobs EXCEPT those where they are already accepted
                queryset = queryset.filter(
                    ~it_filter
                    | Q(
                        applications__student=user.student_profile,
                        applications__status=Application.StatusChoices.ACCEPTED,
                    )
                ).distinct()

            # A hallgató jelentkezésének konkrét státuszának lekérése
            # Getting the specific status of the student's application
            student_app_query = Application.objects.filter(student=user.student_profile, job_offer_id=OuterRef("pk"))
            queryset = queryset.annotate(
                user_application_status=Subquery(student_app_query.values("status")[:1]),
                user_application_closed=Subquery(student_app_query.values("coordinator_approved")[:1]),
            )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        company_id = self.kwargs.get("pk")
        context["company"] = CompanyProfile.objects.select_related("postal_code", "postal_code__city").get(
            pk=company_id
        )

        # Lekérjük a céghez tartozó összes pozíció koordinátorait
        # Ha van legalább egy pozíció koordinátorral, akkor azt megjelenítjük
        job_offers = JobOffer.objects.filter(company_id=company_id).select_related("coordinator")
        coordinators = set()
        for job in job_offers:
            if job.coordinator:
                coordinators.add(job.coordinator)

        context["coordinators"] = list(coordinators)
        context["has_positions_without_coordinator"] = job_offers.filter(coordinator__isnull=True).exists()

        # Az első koordinátor nélküli pozíció (ha van), ahová jelentkezhet a koordinátor
        first_position_without_coordinator = job_offers.filter(coordinator__isnull=True).first()
        context["first_position_without_coordinator"] = first_position_without_coordinator

        return context
