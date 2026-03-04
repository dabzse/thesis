from django.urls import reverse_lazy, reverse
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, CreateView, UpdateView, View
from django.shortcuts import get_object_or_404, redirect, render
from django.db import IntegrityError
from django.db.models import Q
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


class StudentJobOfferListView(StudentRequiredMixin, ListView):
    """
    A diák keresőoldala: Összes aktív álláshirdetés listázása keresési és szűrési lehetőséggel.
    """
    model = JobOffer
    template_name = 'internships/joboffer_browse.html'
    context_object_name = 'job_offers'
    paginate_by = 12

    def get_queryset(self):
        # Alapból csak az aktív (jelentkezhető) hirdetések
        queryset = JobOffer.objects.filter(is_active=True).select_related('company', 'postal_code', 'postal_code__city').order_by('-created_at')

        # IT képzések azonosítása a hallgató profiljából
        if self.request.user.is_authenticated and hasattr(self.request.user, 'student_profile'):
            student_program = self.request.user.student_profile.study_program.name.lower()

            # Kulcsszavak, amik IT szakra utalnak
            it_program_keywords = ['informatikus', 'informatika', 'programtervező', 'szoftver', 'rendszergazda']
            is_it_student = any(kw in student_program for kw in it_program_keywords)

            # Kulcsszavak, amik IT munkára utalnak a dummy adatok (job_faker) alapján
            it_job_keywords = ['fejlesztő', 'developer', 'mérnök', 'engineer', 'tesztelő', 'adminisztrátor', 'cyber', 'data']

            # Q objektumok dinamikus építése az IT szűréshez
            it_filter = Q()
            for kw in it_job_keywords:
                it_filter |= Q(title__icontains=kw)

            if is_it_student:
                # IT szakos csak IT munkákat lát
                queryset = queryset.filter(it_filter)
            else:
                # Nem IT szakos nem lát IT munkákat (pl. pedegógus a tanári állásokat látja)
                queryset = queryset.exclude(it_filter)

        # Keresés kulcsszó alapján (Cím vagy Leírás)
        q = self.request.GET.get('q', '').strip()
        if q:
            queryset = queryset.filter(
                Q(title__icontains=q) | Q(description__icontains=q)
            )

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        # A template könnyebb testreszabása érdekében beküldjük a már leadott jelentkezéseket
        # így a nézeten feltüntethető, hova lőtte el már a jelentkezését
        if self.request.user.is_authenticated:
            applied_jobs = Application.objects.filter(student=self.request.user.student_profile).values_list('job_offer_id', flat=True)
            context['applied_job_ids'] = list(applied_jobs)
        else:
            context['applied_job_ids'] = []
        return context


class StudentJobOfferDetailView(StudentRequiredMixin, View):
    """
    Egy adott hirdetés részleteit mutatja a diáknak, jelentkezési gombbal.
    """
    def get(self, request, pk):

        job_offer = get_object_or_404(JobOffer.objects.select_related('company', 'postal_code', 'postal_code__city'), pk=pk, is_active=True)

        # Ellenőrizzük, hogy a diák már jelentkezett-e erre a hirdetésre
        has_applied = Application.objects.filter(
            student=request.user.student_profile,
            job_offer=job_offer
        ).exists()

        filled_positions = Application.objects.filter(
            job_offer=job_offer,
            status=Application.StatusChoices.ACCEPTED
        ).count()

        is_full = filled_positions >= job_offer.available_positions

        context = {
            'job': job_offer,
            'has_applied': has_applied,
            'filled_positions': filled_positions,
            'is_full': is_full
        }
        return render(request, 'internships/joboffer_detail.html', context)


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
