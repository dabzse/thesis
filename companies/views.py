from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView

from accounts.models import CompanyProfile
from internships.models import Application, JobOffer


class EmployerProfileDetailView(LoginRequiredMixin, UserPassesTestMixin, ListView):
    """
    Diákok és koordinátorok számára publikus cégprofil nézet,
    ami megjeleníti a cég adatait és az aktív álláshirdetéseit.
    ListView-t használunk a hirdetések miatt, a cég adatot context-ben adjuk át.
    """

    def test_func(self):
        """Engedélyezi a hozzáférést diákoknak és koordinátoroknak"""
        return (
            self.request.user.is_authenticated
            and self.request.user.user_type.code in ["student", "coordinator"]
        )

    model = JobOffer
    template_name = "companies/employer_profile_detail.html"
    context_object_name = "active_jobs"

    def get_queryset(self):
        company_id = self.kwargs.get("pk")
        return (
            JobOffer.objects.filter(company_id=company_id, is_active=True)
            .select_related("postal_code", "postal_code__city")
            .order_by("-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        company_id = self.kwargs.get("pk")
        context["company"] = CompanyProfile.objects.select_related(
            "postal_code", "postal_code__city"
        ).get(pk=company_id)

        # Lekérjük a céghez tartozó összes pozíció koordinátorait
        # Ha van legalább egy pozíció koordinátorral, akkor azt megjelenítjük
        job_offers = JobOffer.objects.filter(company_id=company_id).select_related(
            "coordinator"
        )
        coordinators = set()
        for job in job_offers:
            if job.coordinator:
                coordinators.add(job.coordinator)

        context["coordinators"] = list(coordinators)
        context["has_positions_without_coordinator"] = job_offers.filter(
            coordinator__isnull=True
        ).exists()

        # Az első koordinátor nélküli pozíció (ha van), ahová jelentkezhet a koordinátor
        first_position_without_coordinator = job_offers.filter(
            coordinator__isnull=True
        ).first()
        context["first_position_without_coordinator"] = (
            first_position_without_coordinator
        )

        if self.request.user.is_authenticated and hasattr(
            self.request.user, "student_profile"
        ):
            applied_jobs = Application.objects.filter(
                student=self.request.user.student_profile,
                job_offer__company_id=company_id,
            ).values_list("job_offer_id", flat=True)
            context["applied_job_ids"] = list(applied_jobs)
        else:
            context["applied_job_ids"] = []

        return context
