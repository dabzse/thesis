from django.views.generic import ListView
from internships.models import JobOffer, Application
from internships.views import StudentRequiredMixin
from accounts.models import CompanyProfile


class EmployerProfileDetailView(StudentRequiredMixin, ListView):
    """
    Diákok számára publikus cégprofil nézet,
    ami megjeleníti a cég adatait és az aktív álláshirdetéseit.
    ListView-t használunk a hirdetések miatt, a cég adatot context-ben adjuk át.
    """
    model = JobOffer
    template_name = "companies/employer_profile_detail.html"
    context_object_name = "active_jobs"

    def get_queryset(self):
        company_id = self.kwargs.get('pk')
        return JobOffer.objects.filter(
            company_id=company_id,
            is_active=True
        ).select_related('postal_code', 'postal_code__city').order_by('-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        company_id = self.kwargs.get('pk')
        context['company'] = CompanyProfile.objects.select_related('postal_code', 'postal_code__city').get(pk=company_id)

        if self.request.user.is_authenticated and hasattr(self.request.user, 'student_profile'):
            applied_jobs = Application.objects.filter(
                student=self.request.user.student_profile,
                job_offer__company_id=company_id
            ).values_list('job_offer_id', flat=True)
            context['applied_job_ids'] = list(applied_jobs)
        else:
            context['applied_job_ids'] = []

        return context
