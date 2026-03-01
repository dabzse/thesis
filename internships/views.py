from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, CreateView, UpdateView, View
from django.shortcuts import get_object_or_404, redirect
from django.db import IntegrityError
from .models import JobOffer, Application
from .forms import JobOfferForm, ApplicationStatusUpdateForm


class CompanyRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'company'


class StudentRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'student'


# Céges hirdetéskezelés

class JobOfferListView(CompanyRequiredMixin, ListView):
    model = JobOffer
    template_name = 'internships/joboffer_list.html'
    context_object_name = 'job_offers'

    def get_queryset(self):
        return JobOffer.objects.filter(company=self.request.user.company_profile).order_by('-created_at')


class JobOfferCreateView(CompanyRequiredMixin, CreateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = 'internships/joboffer_form.html'
    success_url = reverse_lazy('internships:joboffer_list')

    def form_valid(self, form):
        form.instance.company = self.request.user.company_profile
        messages.success(self.request, "Az álláshirdetés sikeresen létrehozva!")
        return super().form_valid(form)


class JobOfferUpdateView(CompanyRequiredMixin, UpdateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = 'internships/joboffer_form.html'
    success_url = reverse_lazy('internships:joboffer_list')

    def get_queryset(self):
        # Csak a saját hirdetéseit szerkesztheti
        return JobOffer.objects.filter(company=self.request.user.company_profile)

    def form_valid(self, form):
        messages.success(self.request, "Az álláshirdetés sikeresen frissítve!")
        return super().form_valid(form)


# Diák jelentkezés

class ApplicationCreateView(StudentRequiredMixin, View):
    """
    Diák egy kattintással jelentkezik egy meglévő, aktív hirdetésre.
    """
    def post(self, request, pk):
        job_offer = get_object_or_404(JobOffer, pk=pk, is_active=True)
        student_profile = request.user.student_profile

        try:
            Application.objects.create(
                student=student_profile,
                job_offer=job_offer
            )
            messages.success(request, f"Sikeresen jelentkeztél a(z) {job_offer.title} pozícióra!")
        except IntegrityError:
            messages.warning(request, "Erre az állásra már korábban leadtad a jelentkezésedet!")

        # Visszairányítunk oda, ahonnan a kérés jött (HTTP_REFERER), vagy a profilhoz
        next_url = request.META.get('HTTP_REFERER', reverse('accounts:student_profile_edit'))
        return redirect(next_url)


class StudentApplicationListView(StudentRequiredMixin, ListView):
    """
    A diák saját magának kilistázhatja a beadott jelentkezéseit.
    """
    model = Application
    template_name = 'internships/student_application_list.html'
    context_object_name = 'applications'

    def get_queryset(self):
        return (
            Application.objects
            .filter(student=self.request.user.student_profile)
            .select_related('job_offer', 'job_offer__company', 'job_offer__postal_code')
            .order_by('-created_at')
        )


# Cég megtekinti a jelentkezőket

class JobOfferApplicantListView(CompanyRequiredMixin, ListView):
    """
    A cég kilistázza egy adott hirdetésének jelentkezőit.
    """
    model = Application
    template_name = 'internships/joboffer_applicants.html'
    context_object_name = 'applications'

    def get_queryset(self):
        job_offer_id = self.kwargs.get('pk')
        job_offer = get_object_or_404(JobOffer, pk=job_offer_id, company=self.request.user.company_profile)

        return (
            Application.objects
            .filter(job_offer=job_offer)
            .select_related('student', 'student__user', 'student__study_program')
            .order_by('status', '-created_at')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        job_offer_id = self.kwargs.get('pk')
        context['job_offer'] = get_object_or_404(JobOffer, pk=job_offer_id, company=self.request.user.company_profile)
        # Egy üres form példányt is átadunk, amivel a POST kérésnél a státuszt lehet váltani modulárisan
        context['status_form'] = ApplicationStatusUpdateForm()
        return context


class UpdateApplicationStatusView(CompanyRequiredMixin, View):
    """
    A cég frissíti egy hallgató jelentkezésének státuszát, esetleges indoklással.
    """
    def post(self, request, pk, app_id):
        job_offer = get_object_or_404(JobOffer, pk=pk, company=request.user.company_profile)
        application = get_object_or_404(Application, pk=app_id, job_offer=job_offer)

        form = ApplicationStatusUpdateForm(request.POST, instance=application)
        if form.is_valid():
            form.save()
            messages.success(request, "A jelentkezés státusza sikeresen frissítve!")
        else:
            # Összegyűjtjük a hibaüzeneteket stringként (pl. kötelező indoklás hiánya)
            error_msg = " ".join([error for errors in form.errors.values() for error in errors])
            messages.error(request, f"Hiba a frissítés során: {error_msg}")

        return redirect('internships:joboffer_applicants', pk=pk)
