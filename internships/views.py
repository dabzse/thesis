import random
from django.http import JsonResponse, HttpResponseForbidden
from django.urls import reverse_lazy, reverse
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, CreateView, UpdateView, View
from django.shortcuts import get_object_or_404, redirect, render
from django.db import IntegrityError
from django.db.models import Q, OuterRef, Subquery
from django.utils import timezone
from accounts.models import CompanyProfile, CoordinatorProfile
from .models import JobOffer, Application, Semester, InternshipLog
from .forms import JobOfferForm, ApplicationStatusUpdateForm, InternshipLogForm, CoordinatorDelegationForm, JobOfferTransferForm


class CompanyRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'company'


class StudentRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'student'


class CoordinatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'coordinator'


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
        job_offer = self.get_object()
        has_applications = Application.objects.filter(job_offer=job_offer).exists()

        if has_applications:
            # 1. Lekérjük a pending jelentkezéseket
            pending_apps = Application.objects.filter(job_offer=job_offer, status=Application.StatusChoices.PENDING)

            # Üzenet beállítása
            for app in pending_apps:
                app.status = Application.StatusChoices.MODIFIED_OFFER
                app.rejection_reason = "A hirdetés feltételei jelentősen módosultak, ezért a korábbi jelentkezésed automatikusan visszavonásra került. Kérjük, vizsgáld felül az új feltételeket, és ha még mindig aktuális, jelentkezz újra az új hirdetésre!"
                app.save()

            # (Email küldése a diákoknak és a koordinátornak később beköthető ide a Django mail modullal)

            # 3. Eredeti modell visszaállítása memóriában az eredeti állapotra a form mentése előtt, hogy az adatbázisban is érintetlen maradjon az archiváláshoz.
            old_job_offer = JobOffer.objects.get(pk=job_offer.pk)
            old_job_offer.is_active = False
            old_job_offer.save()

            # 4. Új hirdetés létrehozása a form adatai alapján
            new_job_offer = form.save(commit=False)
            new_job_offer.pk = None  # Trigger egy új beszúrást az adatbázisban
            new_job_offer.is_active = True
            new_job_offer.is_approved = False  # Újra jóvá kell hagyni
            new_job_offer.approved_by = None
            new_job_offer.approved_at = None
            new_job_offer.save()

            messages.warning(self.request, "A hirdetésen már voltak jelentkezők, így azt archiváltuk és lejelentkeztettük őket. Egy teljesen új hirdetést hoztunk létre az adataiddal, ami koordinátori jóváhagyásra vár.")
            return redirect(self.success_url)

        messages.success(self.request, "Az álláshirdetés sikeresen frissítve!")
        return super().form_valid(form)


# Diák jelentkezés

class ApplicationCreateView(StudentRequiredMixin, View):
    """
    Diák egy kattintással jelentkezik egy meglévő, aktív hirdetésre.
    """
    def post(self, request, pk):
        fallback_url = reverse('accounts:student_profile_edit')
        current_semester = Semester.objects.filter(is_current=True).first()

        if settings.REQUIRE_ACTIVE_SEMESTER and not current_semester:
            messages.error(request, "Jelenleg nincs aktív jelentkezési időszak (szemeszter) a rendszerben.")
            next_url = request.META.get('HTTP_REFERER', fallback_url)
            return redirect(next_url)

        job_offer = get_object_or_404(JobOffer, pk=pk, is_active=True)
        student_profile = request.user.student_profile

        # Ellenőrizzük, hogy van-e már elfogadott jelentkezése az aktuális félévben
        has_accepted = False
        if current_semester:
            has_accepted = Application.objects.filter(
                student=student_profile,
                semester=current_semester,
                status=Application.StatusChoices.ACCEPTED
            ).exists()

        if has_accepted:
            messages.error(request, "Téged már felvettek egy pozícióra! Nem jelentkezhetsz további állásokra.")
            next_url = request.META.get('HTTP_REFERER', fallback_url)
            return redirect(next_url)

        # Ellenőrizzük a határokat az aktuális félévre
        active_apps = 0
        if current_semester:
            active_apps = Application.objects.filter(
                student=student_profile,
                semester=current_semester,
                status__in=[Application.StatusChoices.PENDING]  # ACCEPTED már kivan szűrve fent
            ).count()
        else:
            active_apps = Application.objects.filter(
                student=student_profile,
                status__in=[Application.StatusChoices.PENDING]
            ).count()

        if active_apps >= settings.MAX_ACTIVE_APPLICATIONS:
            messages.error(request, f"Elérted a maximálisan megengedett aktív jelentkezések számát ({settings.MAX_ACTIVE_APPLICATIONS}).")
            next_url = request.META.get('HTTP_REFERER', fallback_url)
            return redirect(next_url)

        try:
            Application.objects.create(
                student=student_profile,
                job_offer=job_offer,
                semester=current_semester
            )
            messages.success(request, f"Sikeresen jelentkeztél a(z) {job_offer.title} pozícióra!")
        except IntegrityError:
            messages.warning(request, "Erre az állásra már korábban leadtad a jelentkezésedet!")

        # Visszairányítunk oda, ahonnan a kérés jött (HTTP_REFERER), vagy a profilhoz
        next_url = request.META.get('HTTP_REFERER', fallback_url)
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

            # A hallgató jelentkezésének konkrét státuszának lekérése a gyakorlatra vonatkozóan

            student_app_status = Application.objects.filter(
                student=self.request.user.student_profile,
                job_offer_id=OuterRef('pk')
            ).values('status')[:1]
            queryset = queryset.annotate(user_application_status=Subquery(student_app_status))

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
            current_semester = Semester.objects.filter(is_current=True).first()

            context['max_active_applications'] = settings.MAX_ACTIVE_APPLICATIONS

            if current_semester:
                context['has_accepted_application'] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    semester=current_semester,
                    status=Application.StatusChoices.ACCEPTED
                ).exists()

                context['active_applications_count'] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    semester=current_semester,
                    status=Application.StatusChoices.PENDING
                ).count()
            else:
                context['has_accepted_application'] = False
                context['active_applications_count'] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    status=Application.StatusChoices.PENDING
                ).count()
        else:
            context['active_applications_count'] = 0
        return context


class StudentJobOfferDetailView(StudentRequiredMixin, View):
    """
    Egy adott hirdetés részleteit mutatja a diáknak, jelentkezési gombbal.
    """
    def get(self, request, pk):

        job_offer = get_object_or_404(JobOffer.objects.select_related('company', 'postal_code', 'postal_code__city'), pk=pk, is_active=True)

        # Ellenőrizzük, hogy a diák már jelentkezett-e erre a hirdetésre
        application = Application.objects.filter(
            student=request.user.student_profile,
            job_offer=job_offer
        ).first()

        has_applied = application is not None
        application_status = application.status if application else None

        filled_positions = Application.objects.filter(
            job_offer=job_offer,
            status=Application.StatusChoices.ACCEPTED
        ).count()

        is_full = filled_positions >= job_offer.available_positions

        current_semester = Semester.objects.filter(is_current=True).first()

        if current_semester:
            has_accepted_application = Application.objects.filter(
                student=request.user.student_profile,
                semester=current_semester,
                status=Application.StatusChoices.ACCEPTED
            ).exists()

            active_applications_count = Application.objects.filter(
                student=request.user.student_profile,
                semester=current_semester,
                status=Application.StatusChoices.PENDING
            ).count()
        else:
            has_accepted_application = False
            active_applications_count = Application.objects.filter(
                student=request.user.student_profile,
                status=Application.StatusChoices.PENDING
            ).count()

        context = {
            'job': job_offer,
            'current_semester': current_semester,
            'has_applied': has_applied,
            'application_status': application_status,
            'filled_positions': filled_positions,
            'is_full': is_full,
            'max_active_applications': settings.MAX_ACTIVE_APPLICATIONS,
            'active_applications_count': active_applications_count,
            'has_accepted_application': has_accepted_application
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
            saved_app = form.save()

            # Automatikus lejelentkeztetés logikája
            if saved_app.status == Application.StatusChoices.ACCEPTED and saved_app.semester:
                # Csak az azonos félévben lévő jelentkezéseket vonjuk vissza
                other_applications = Application.objects.filter(
                    student=saved_app.student,
                    semester=saved_app.semester,
                    status=Application.StatusChoices.PENDING
                ).exclude(pk=saved_app.pk)

                if other_applications.exists():
                    other_applications.update(
                        status=Application.StatusChoices.WITHDRAWN_AUTO,
                        rejection_reason="A rendszer automatikusan visszavonta, mert a hallgató más pozícióban kiválasztásra került."
                    )

            messages.success(request, "A jelentkezés státusza sikeresen frissítve!")
        else:
            # Összegyűjtjük a hibaüzeneteket stringként (pl. kötelező indoklás hiánya)
            error_msg = " ".join([error for errors in form.errors.values() for error in errors])
            messages.error(request, f"Hiba a frissítés során: {error_msg}")

        return redirect('internships:joboffer_applicants', pk=pk)


# Moderáció (Koordinátorok)

class CoordinatorDashboardView(CoordinatorRequiredMixin, View):
    """
    Koordinátori áttekintő dashboard: Cégek és a hozzájuk tartozó hallgatók adott félévben.
    """
    def get(self, request):
        semester_list = Semester.objects.all().order_by('-name')

        # Az aktuális félév kiválasztása
        semester_id = request.GET.get('semester')
        if semester_id:
            try:
                selected_semester = Semester.objects.get(pk=semester_id)
            except Semester.DoesNotExist:
                selected_semester = semester_list.filter(is_current=True).first() or semester_list.first()
        else:
            selected_semester = semester_list.filter(is_current=True).first() or semester_list.first()

        # Cégek kiválasztása, ahol a koordinátor legalább egy hirdetést jóváhagyott
        my_companies = CompanyProfile.objects.filter(
            job_offers__approved_by=request.user
        ).distinct().order_by('company_name')

        # Delegált (akik engem helyettesnek jelöltek ki)
        delegators = request.user.coordinator_profile.delegated_from.all()
        delegator_users = [d.user for d in delegators]

        delegated_companies = CompanyProfile.objects.filter(
            job_offers__approved_by__in=delegator_users
        ).distinct().exclude(id__in=my_companies).order_by('company_name')

        def get_dashboard_data(companies_queryset):
            data = []
            for company in companies_queryset:
                applications = Application.objects.filter(
                    job_offer__company=company,
                    semester=selected_semester
                ).select_related('student__user', 'job_offer').order_by('job_offer__title', '-created_at')

                data.append({
                    'company': company,
                    'applications': applications,
                    'app_count': applications.count()
                })
            return data

        my_dashboard_data = get_dashboard_data(my_companies)
        delegated_dashboard_data = get_dashboard_data(delegated_companies)

        # Helyettesítő form
        delegation_form = CoordinatorDelegationForm(instance=request.user.coordinator_profile)
        # Pozíció átadás form
        my_jobs = JobOffer.objects.filter(approved_by=request.user).select_related('company').order_by('company__company_name', 'title')
        transfer_form = JobOfferTransferForm(my_jobs, request.user)

        context = {
            'semesters': semester_list,
            'selected_semester': selected_semester,
            'dashboard_data': my_dashboard_data,
            'delegated_dashboard_data': delegated_dashboard_data,
            'delegators': delegators,
            'delegation_form': delegation_form,
            'transfer_form': transfer_form,
        }

        return render(request, 'internships/coordinator_dashboard.html', context)


class CoordinatorDelegationUpdateView(CoordinatorRequiredMixin, UpdateView):
    """
    Kiválasztott helyettesítők frissítése a koordinátor számára.
    """
    model = CoordinatorProfile
    form_class = CoordinatorDelegationForm

    def get_object(self, queryset=None):
        return self.request.user.coordinator_profile

    def get_success_url(self):
        messages.success(self.request, "A helyettesítők listája sikeresen frissítve lett.")
        return reverse('internships:coordinator_dashboard')


class JobOfferTransferView(CoordinatorRequiredMixin, View):
    """
    Egy kiválasztott pozíció (és a hozzá tartozó diákok) gyors átadása egy másik koordinátornak.
    Ehhez átírjuk az adott álláshirdetés jóváhagyóját.
    """
    def post(self, request):
        my_jobs = JobOffer.objects.filter(approved_by=request.user)
        form = JobOfferTransferForm(my_jobs, request.user, request.POST)

        if form.is_valid():
            job_offer = form.cleaned_data['job_offer']
            new_coordinator = form.cleaned_data['new_coordinator']

            # Frissítjük a hirdetést amit ez a felhasználó hagyott jóvá
            job_offer.approved_by = new_coordinator
            job_offer.save()

            messages.success(request, f"A '{job_offer.title}' (Cég: {job_offer.company.company_name}) pozíció kezelése sikeresen átadva {new_coordinator.username} részére!")
        else:
            messages.error(request, "Hiba a pozíció átadása során. Kérjük próbáld újra.")

        return redirect('internships:coordinator_dashboard')


class JobOfferModerationListView(CoordinatorRequiredMixin, ListView):
    """
    Koordinátorok listanézete a még jóváhagyásra váró álláshirdetésekről.
    """
    model = JobOffer
    template_name = 'internships/joboffer_moderation_list.html'
    context_object_name = 'job_offers'
    paginate_by = 15

    def get_queryset(self):
        return (
            JobOffer.objects
            .filter(is_approved=False)
            .select_related('company', 'postal_code', 'postal_code__city')
            .order_by('-created_at')
        )


class CoordinatorJobOfferDetailView(CoordinatorRequiredMixin, View):
    """
    Részletes nézet a koordinátorok számára a moderálandó hirdetésekről.
    """
    def get(self, request, pk):
        job_offer = get_object_or_404(JobOffer.objects.select_related('company', 'postal_code', 'postal_code__city', 'company__user'), pk=pk)
        return render(request, 'internships/joboffer_moderation_detail.html', {'job': job_offer})


class JobOfferApproveView(CoordinatorRequiredMixin, View):
    """
    Kiválasztott álláshirdetés jóváhagyása vagy elutasítása.
    """
    def post(self, request, pk):
        job_offer = get_object_or_404(JobOffer, pk=pk)
        action = request.POST.get('action')

        if action == 'approve':
            job_offer.is_approved = True
            job_offer.approved_by = request.user
            job_offer.approved_at = timezone.now()
            job_offer.save()
            messages.success(request, f"A(z) '{job_offer.title}' hirdetés sikeresen jóváhagyva.")
        elif action == 'reject':
            job_offer.is_active = False
            job_offer.save()
            messages.success(request, f"A(z) '{job_offer.title}' hirdetés elutasítva.")

        return redirect('internships:moderation_list')


# GYAKORLATI NAPLÓ

class InternshipLogListView(StudentRequiredMixin, ListView):
    """
    Diák: Saját naplóbejegyzéseinek listázása egy adott jelentkezéshez (ami ACCEPTED).
    Az aktuális óraszámot is kiszámolja a sablon számára.
    """
    model = InternshipLog
    template_name = 'internships/internship_log_student.html'
    context_object_name = 'logs'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application,
            pk=self.kwargs['application_id'],
            student=self.request.user.student_profile,
            status=Application.StatusChoices.ACCEPTED
        )
        return InternshipLog.objects.filter(application=self.application).order_by('-date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['application'] = self.application

        # Összes ledolgozott óra számítása
        total_hours = sum(log.hours_worked for log in context['logs'])
        context['total_hours'] = total_hours

        # A kötelező óraszámot a hallgató képzési szintje határozza meg
        context['required_hours'] = self.application.student.required_internship_hours

        return context


class InternshipLogCreateView(StudentRequiredMixin, CreateView):
    """
    Diák: Új napló bejegyzés rögzítése.
    """
    model = InternshipLog
    form_class = InternshipLogForm
    template_name = 'internships/internship_log_student_form.html'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def dispatch(self, request, *args, **kwargs):
        self.application = get_object_or_404(
            Application,
            pk=self.kwargs['application_id'],
            student=self.request.user.student_profile,
            status=Application.StatusChoices.ACCEPTED
        )
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not hasattr(kwargs.get('instance'), 'application') or kwargs['instance'].application is None:
            if 'instance' not in kwargs or kwargs['instance'] is None:
                kwargs['instance'] = self.model()
            kwargs['instance'].application = self.application
        return kwargs

    def form_valid(self, form):
        form.instance.application = self.application
        messages.success(self.request, "A naplóbejegyzés sikeresen rögzítve.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('internships:student_internship_logs', kwargs={'application_id': self.application.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['application'] = self.application
        return context


class InternshipLogUpdateView(StudentRequiredMixin, UpdateView):
    """
    Diák: Meglévő, MÉG NEM HITELESÍTETT napló bejegyzés módosítása.
    """
    model = InternshipLog
    form_class = InternshipLogForm
    template_name = 'internships/internship_log_student_form.html'

    def get_queryset(self):
        """Csak a saját és még alá nem írt bejegyzéseket szerkesztheti."""
        return InternshipLog.objects.filter(
            application__student=self.request.user.student_profile,
            employer_signed=False,
            student_signed=False
        )

    def form_valid(self, form):
        messages.success(self.request, "A naplóbejegyzés sikeresen módosítva.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse('internships:student_internship_logs', kwargs={'application_id': self.object.application.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['application'] = self.object.application
        return context


class SignatureGenerateVerifyView(LoginRequiredMixin, View):
    """
    API végpont a 6 jegyű hitelesítési kód generálásához és ellenőrzéséhez.
    Mind a diák, mind a mentor ezt használja az 'InternshipLog' véglegesítéséhez.
    """

    def get(self, request, log_id):
        # 1. Kód generálása (megnyitotta a modalt)
        log = get_object_or_404(InternshipLog, id=log_id)

        # Jogosultság ellenőrzése
        is_student = hasattr(request.user, 'student_profile') and log.application.student == request.user.student_profile
        is_employer = hasattr(request.user, 'company_profile') and log.application.job_offer.company == request.user.company_profile

        if not (is_student or is_employer):
            return JsonResponse({'error': 'Nincs jogosultságod ehhez a bejegyzéshez.'}, status=403)

        # Generálunk egy 6 jegyű kódot
        auth_code = str(random.randint(100000, 999999))

        # Eltároljuk a session-ben a kódhoz tartozó log ID-t és a lejárati időt (20 másodperc = kb. 25-öt hagyunk hálózati késéssel)
        expire_at = timezone.now() + timezone.timedelta(seconds=25)

        request.session[f'auth_code_{log_id}'] = {
            'code': auth_code,
            'expire_at': expire_at.timestamp()
        }

        return JsonResponse({'code': auth_code})

    def post(self, request, log_id):
        # 2. Kód ellenőrzése és lementése (rányomott a hitelesítésre)
        log = get_object_or_404(InternshipLog, id=log_id)
        submitted_code = request.POST.get('code')

        is_student = hasattr(request.user, 'student_profile') and log.application.student == request.user.student_profile
        is_employer = hasattr(request.user, 'company_profile') and log.application.job_offer.company == request.user.company_profile

        if not (is_student or is_employer):
            return JsonResponse({'success': False, 'message': 'Nincs jogosultságod ehhez a bejegyzéshez.'}, status=403)

        session_data = request.session.get(f'auth_code_{log_id}')

        if not session_data:
            return JsonResponse({'success': False, 'message': 'Nem található érvényes kód. Kérj újat!'})

        # Lejárt-e az idő?
        if timezone.now().timestamp() > session_data['expire_at']:
            del request.session[f'auth_code_{log_id}']
            return JsonResponse({'success': False, 'message': 'A kód érvényessége lejárt (20 másodperc).'})

        if session_data['code'] != submitted_code:
            return JsonResponse({'success': False, 'message': 'Hibás biztonsági kód!'})

        # Ha minden jó, rögzítjük az aláírást
        if is_student:
            log.student_signed = True
            log.student_signed_at = timezone.now()
        elif is_employer:
            log.employer_signed = True
            log.employer_signed_at = timezone.now()

        log.save()

        # Töröljük a session-ből a biztonság kedvéért
        del request.session[f'auth_code_{log_id}']

        return JsonResponse({'success': True, 'message': 'Sikeres hitelesítés!'})


class EmployerInternshipLogListView(CompanyRequiredMixin, ListView):
    """
    Munkáltató: Egy kiválasztott diák (Application) gyakorlati naplójának megtekintése és jóváhagyása.
    """
    model = InternshipLog
    template_name = 'internships/internship_log_employer.html'
    context_object_name = 'logs'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application.objects.select_related('student__user', 'student__study_program', 'job_offer'),
            pk=self.kwargs['application_id'],
            job_offer__company=self.request.user.company_profile,
            status=Application.StatusChoices.ACCEPTED
        )
        return InternshipLog.objects.filter(application=self.application).order_by('-date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['application'] = self.application

        # Összesített óraszám kiszámítása a cégnek is
        total_hours = sum(log.hours_worked for log in context['logs'])
        context['total_hours'] = total_hours

        context['required_hours'] = self.application.student.required_internship_hours

        return context


class CoordinatorInternshipLogListView(CoordinatorRequiredMixin, ListView):
    """
    Koordinátor: Egy kiválasztott diák (Application) gyakorlati naplójának megtekintése (Csak olvasható).
    """
    model = InternshipLog
    template_name = 'internships/internship_log_coordinator.html'
    context_object_name = 'logs'

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application.objects.select_related('student__user', 'student__study_program', 'job_offer__company'),
            pk=self.kwargs['application_id'],
            status=Application.StatusChoices.ACCEPTED
        )
        return InternshipLog.objects.filter(application=self.application).order_by('-date', '-created_at')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['application'] = self.application

        total_hours = sum(log.hours_worked for log in context['logs'])
        context['total_hours'] = total_hours

        context['required_hours'] = self.application.student.required_internship_hours

        return context


class CoordinatorInternshipLogFinalizeView(CoordinatorRequiredMixin, View):
    """
    Koordinátor hitelesíti és lezárja a hallgató gyakorlatát, megjegyzést is fűzve hozzá.
    """
    def post(self, request, application_id):
        application = get_object_or_404(
            Application,
            pk=application_id,
            status=Application.StatusChoices.ACCEPTED
        )

        comment = request.POST.get('coordinator_comment', '')

        application.coordinator_approved = True
        application.coordinator_approved_at = timezone.now()
        application.coordinator_comment = comment
        application.save()

        messages.success(request, "A szakmai gyakorlati napló sikeresen lezárva és hitelesítve lett!")
        return redirect('internships:coordinator_internship_logs', application_id=application_id)


class InternshipLogPDFPrintView(LoginRequiredMixin, View):
    """
    "PDF generáló" / Nyomtatható nézet a szakmai gyakorlati naplóhoz.
    CSS Media Print segítségével tiszta A4-es dokumentum formázással.
    """
    def get(self, request, application_id):
        application = get_object_or_404(
            Application.objects.select_related('student__user', 'student__study_program', 'job_offer__company', 'job_offer__company__user'),
            pk=application_id,
            status=Application.StatusChoices.ACCEPTED
        )

        # Jogosultság ellenőrzése
        is_student = hasattr(request.user, 'student_profile') and application.student == request.user.student_profile
        is_employer = hasattr(request.user, 'company_profile') and application.job_offer.company == request.user.company_profile
        is_coordinator = hasattr(request.user, 'coordinator_profile')

        if not (is_student or is_employer or is_coordinator):
            return HttpResponseForbidden("Nincs jogosultságod ehhez a dokumentumhoz.")

        logs = InternshipLog.objects.filter(application=application).order_by('date')
        total_hours = sum(log.hours_worked for log in logs)

        context = {
            'application': application,
            'logs': logs,
            'total_hours': total_hours,
            'required_hours': application.student.required_internship_hours,
            'current_date': timezone.now()
        }

        return render(request, 'internships/internship_log_print.html', context)
