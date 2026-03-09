import random
import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import IntegrityError, transaction
from django.db.models import Q, OuterRef, Subquery
from django.http import JsonResponse, HttpResponseForbidden
from django.urls import reverse_lazy, reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.shortcuts import get_object_or_404, redirect, render
from django.views.generic import ListView, CreateView, UpdateView, View

from accounts.models import CompanyProfile, CoordinatorProfile, Region
from .models import JobOffer, Application, Semester, InternshipLog, CoordinatorRequest
from .forms import JobOfferForm, ApplicationStatusUpdateForm, InternshipLogForm, CoordinatorDelegationForm, JobOfferTransferForm, CompanyTransferForm


COORDINATOR_DASHBOARD_URL_NAME = 'internships:coordinator_dashboard'
COORDINATOR_INTERNSHIP_LOGS_URL_NAME = 'internships:coordinator_internship_logs'
COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG = 'Ez a kérelem már nem feldolgozható.'
EMPLOYER_PROFILE_DETAIL_URL_NAME = 'companies:employer_profile_detail'
JOBOFFER_LIST_URL_NAME = 'internships:joboffer_list'
STUDENT_INTERNSHIP_LOGS_URL_NAME = 'internships:student_internship_logs'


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
    success_url = reverse_lazy(JOBOFFER_LIST_URL_NAME)

    def form_valid(self, form):
        form.instance.company = self.request.user.company_profile
        messages.success(self.request, "Az álláshirdetés sikeresen létrehozva!")
        return super().form_valid(form)


class JobOfferUpdateView(CompanyRequiredMixin, UpdateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = 'internships/joboffer_form.html'
    success_url = reverse_lazy(JOBOFFER_LIST_URL_NAME)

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
        # PENDING, CALLED és RESERVED státuszok mind "aktív" jelentkezésnek számítanak
        active_apps = 0
        if current_semester:
            active_apps = Application.objects.filter(
                student=student_profile,
                semester=current_semester,
                status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
            ).count()
        else:
            active_apps = Application.objects.filter(
                student=student_profile,
                status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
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
        # Alapból csak az aktív (jelentkezhető) és jóváhagyott hirdetések
        queryset = JobOffer.objects.filter(is_active=True, is_approved=True).select_related('company', 'postal_code', 'postal_code__city').order_by('-created_at')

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

        # Megye / régió alapú szűrés (region paraméter: Region id)
        region_id = self.request.GET.get('region')
        if region_id:
            queryset = queryset.filter(postal_code__city__region__id=region_id)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q', '')
        # Elérhető régiók listája a szűrőhöz
        context['regions'] = Region.objects.all().order_by('country__code', 'name')
        context['selected_region'] = self.request.GET.get('region')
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
                    status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
                ).count()
            else:
                context['has_accepted_application'] = False
                context['active_applications_count'] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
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
                status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
            ).count()
        else:
            has_accepted_application = False
            active_applications_count = Application.objects.filter(
                student=request.user.student_profile,
                status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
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

    def dispatch(self, request, *args, **kwargs):
        job_offer = get_object_or_404(
            JobOffer,
            pk=self.kwargs.get('pk'),
            company=request.user.company_profile,
        )

        if not job_offer.is_approved:
            messages.warning(
                request,
                "A jelentkezők listája csak jóváhagyott hirdetés esetén érhető el.",
            )
            return redirect(JOBOFFER_LIST_URL_NAME)

        return super().dispatch(request, *args, **kwargs)

    def get_queryset(self):
        job_offer_id = self.kwargs.get('pk')
        job_offer = get_object_or_404(
            JobOffer,
            pk=job_offer_id,
            company=self.request.user.company_profile,
            is_approved=True,
        )

        return (
            Application.objects
            .filter(job_offer=job_offer)
            .select_related('student', 'student__user', 'student__study_program')
            .order_by('status', '-created_at')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        job_offer_id = self.kwargs.get('pk')
        context['job_offer'] = get_object_or_404(
            JobOffer,
            pk=job_offer_id,
            company=self.request.user.company_profile,
            is_approved=True,
        )
        # Egy üres form példányt is átadunk, amivel a POST kérésnél a státuszt lehet váltani modulárisan
        context['status_form'] = ApplicationStatusUpdateForm()
        return context


class UpdateApplicationStatusView(CompanyRequiredMixin, View):
    """
    A cég frissíti egy hallgató jelentkezésének státuszát, esetleges indoklással.
    """
    def post(self, request, pk, app_id):
        job_offer = get_object_or_404(JobOffer, pk=pk, company=request.user.company_profile)

        if not job_offer.is_approved:
            messages.error(
                request,
                "A jelentkezések státusza csak jóváhagyott hirdetésnél módosítható.",
            )
            return redirect(JOBOFFER_LIST_URL_NAME)

        application = get_object_or_404(Application, pk=app_id, job_offer=job_offer)

        form = ApplicationStatusUpdateForm(request.POST, instance=application)
        if form.is_valid():
            saved_app = form.save()

            # Automatikus lejelentkeztetés logikája - csak ACCEPTED esetén
            # CALLED és RESERVED esetén a diák megtarthatja más jelentkezéseit
            if saved_app.status == Application.StatusChoices.ACCEPTED and saved_app.semester:
                # Csak az azonos félévben lévő jelentkezéseket vonjuk vissza
                # PENDING és CALLED státuszú jelentkezéseket is visszavonjuk
                other_applications = Application.objects.filter(
                    student=saved_app.student,
                    semester=saved_app.semester,
                    status__in=[Application.StatusChoices.PENDING, Application.StatusChoices.CALLED, Application.StatusChoices.RESERVED]
                ).exclude(pk=saved_app.pk)

                if other_applications.exists():
                    other_applications.update(
                        status=Application.StatusChoices.WITHDRAWN_AUTO,
                        rejection_reason="A rendszer automatikusan visszavonta, mert a hallgató más pozícióban elfogadásra került."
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
    Koordinátori áttekintő dashboard: 
    - Saját cégek és pozíciók
    - Delegált cégek
    - Függőben lévő cégek és pozíciók
    - Összes koordinátor és admin
    - Saját diákok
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

        # Cégek kiválasztása, ahol a koordinátor jóváhagyó vagy felelős koordinátor.
        # Ez lefedi az "összes hozzám tartozó cég" elvárást.
        my_scope_filter = Q(job_offers__approved_by=request.user) | Q(job_offers__coordinator=request.user)
        my_companies = CompanyProfile.objects.filter(my_scope_filter).distinct().order_by('company_name')

        # Delegált (akik engem helyettesnek jelöltek ki)
        delegators = request.user.coordinator_profile.delegated_from.all()
        delegator_users = [d.user for d in delegators]

        delegated_scope_filter = Q(job_offers__approved_by__in=delegator_users) | Q(job_offers__coordinator__in=delegator_users)
        delegated_companies = (
            CompanyProfile.objects
            .filter(delegated_scope_filter)
            .distinct()
            .exclude(id__in=my_companies.values_list('id', flat=True))
            .order_by('company_name')
        )

        # Függőben lévő cégek (még nem jóváhagyott cégek)
        pending_companies = CompanyProfile.objects.filter(is_approved=False).order_by('-created_at')

        # Függőben lévő pozíciók (még nem jóváhagyott álláshirdetések)
        pending_job_offers = JobOffer.objects.filter(
            is_approved=False
        ).select_related('company', 'postal_code', 'postal_code__city').order_by('-created_at')

        def get_dashboard_data(companies_queryset, scope_q):
            data = []
            for company in companies_queryset:
                applications = Application.objects.filter(
                    scope_q,
                    job_offer__company=company,
                    semester=selected_semester
                ).select_related('student__user', 'job_offer').order_by('job_offer__title', '-created_at')

                data.append({
                    'company': company,
                    'applications': applications,
                    'app_count': applications.count()
                })
            return data

        my_dashboard_data = get_dashboard_data(
            my_companies,
            Q(job_offer__approved_by=request.user) | Q(job_offer__coordinator=request.user),
        )
        delegated_dashboard_data = get_dashboard_data(
            delegated_companies,
            Q(job_offer__approved_by__in=delegator_users) | Q(job_offer__coordinator__in=delegator_users),
        )

        # Koordinátori kérelmek, ahol én vagyok a current_reviewer és pending státuszban van
        pending_requests = CoordinatorRequest.objects.filter(
            current_reviewer=request.user,
            status=CoordinatorRequest.StatusChoices.PENDING
        ).select_related('job_offer__company', 'requester').order_by('-created_at')

        # Összes koordinátor és admin lista
        user_model = get_user_model()
        all_coordinators = CoordinatorProfile.objects.select_related('user').order_by('user__username')
        all_admins = user_model.objects.filter(is_staff=True).order_by('username')

        # Helyettesítő form
        delegation_form = CoordinatorDelegationForm(instance=request.user.coordinator_profile)
        # Pozíció átadás form
        my_jobs = JobOffer.objects.filter(approved_by=request.user).select_related('company').order_by('company__company_name', 'title')
        transfer_form = JobOfferTransferForm(my_jobs, request.user)
        company_transfer_form = CompanyTransferForm(my_companies, request.user)

        context = {
            'semesters': semester_list,
            'selected_semester': selected_semester,
            'dashboard_data': my_dashboard_data,
            'delegated_dashboard_data': delegated_dashboard_data,
            'delegators': delegators,
            'delegation_form': delegation_form,
            'transfer_form': transfer_form,
            'company_transfer_form': company_transfer_form,
            'pending_requests': pending_requests,
            'pending_companies': pending_companies,
            'pending_job_offers': pending_job_offers,
            'all_coordinators': all_coordinators,
            'all_admins': all_admins,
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
        return reverse(COORDINATOR_DASHBOARD_URL_NAME)


class JobOfferTransferView(CoordinatorRequiredMixin, View):
    """
    Egy kiválasztott pozíció koordinátori kezelésének átadása egy másik koordinátornak.
    Ez pozíciószintű átadás: az adott hirdetés `approved_by` mezőjét írjuk át.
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

            messages.success(request, mark_safe(f"A '<strong>{job_offer.title}</strong>' (Cég: <strong>{job_offer.company.company_name}</strong>) pozíció jóváhagyói kezelése sikeresen átadva <strong>{new_coordinator.username}</strong> részére."))
        else:
            messages.error(request, "Hiba a pozíció átadása során. Kérjük próbáld újra.")

        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class CompanyTransferView(CoordinatorRequiredMixin, View):
    """
    Teljes cégszintű koordinátori átadás.
    A kiválasztott céghez tartozó, a jelenlegi koordinátorhoz kapcsolódó hirdetéseken
    a jóváhagyói és felelős koordinátori mező átadásra kerül.
    """
    def post(self, request):
        my_companies = CompanyProfile.objects.filter(
            Q(job_offers__approved_by=request.user) | Q(job_offers__coordinator=request.user)
        ).distinct()
        form = CompanyTransferForm(my_companies, request.user, request.POST)

        if not form.is_valid():
            messages.error(request, "Hiba a cég átadása során. Kérjük próbáld újra.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        company = form.cleaned_data['company']
        new_coordinator = form.cleaned_data['new_coordinator']

        # Csak az aktuális koordinátor hatáskörébe tartozó hirdetéseken végzünk átadást.
        managed_jobs_qs = JobOffer.objects.filter(company=company).filter(
            Q(approved_by=request.user) | Q(coordinator=request.user)
        )

        transferred_jobs_count = managed_jobs_qs.count()
        if transferred_jobs_count == 0:
            messages.warning(request, "A kiválasztott cégnél nincs átadható, hozzád rendelt pozíció.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        with transaction.atomic():
            managed_jobs_qs.filter(approved_by=request.user).update(approved_by=new_coordinator)
            managed_jobs_qs.filter(coordinator=request.user).update(coordinator=new_coordinator)

        messages.success(
            request,
            mark_safe(
                f"A <strong>{company.company_name}</strong> céghez tartozó "
                f"<strong>{transferred_jobs_count}</strong> pozíció koordinátori kezelése "
                f"sikeresen átadva <strong>{new_coordinator.username}</strong> részére."
            ),
        )
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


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

        # Cég összes koordinátorának listázása
        company_coordinators = JobOffer.objects.filter(
            company=job_offer.company,
            coordinator__isnull=False
        ).select_related('coordinator', 'coordinator__coordinator_profile').values_list('coordinator', 'coordinator__first_name', 'coordinator__last_name', 'coordinator__email').distinct()

        # Formázott koordinátor lista
        coordinators_list = [
            {
                'full_name': f"{first_name} {last_name}".strip() or email.split('@')[0],
                'email': email
            }
            for _, first_name, last_name, email in company_coordinators
        ]

        # Foglalt helyek számítása
        filled_positions = Application.objects.filter(
            job_offer=job_offer,
            status=Application.StatusChoices.ACCEPTED
        ).count()

        return render(request, 'internships/joboffer_moderation_detail.html', {
            'job': job_offer,
            'company_coordinators': coordinators_list,
            'filled_positions': filled_positions
        })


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
        return reverse(STUDENT_INTERNSHIP_LOGS_URL_NAME, kwargs={'application_id': self.application.pk})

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
        return reverse(STUDENT_INTERNSHIP_LOGS_URL_NAME, kwargs={'application_id': self.object.application.pk})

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

        # Jogosultság ellenőrzése: lezárhatja a jóváhagyó, a felelős koordinátor,
        # illetve ezek delegált helyettesítője.
        if not hasattr(request.user, 'coordinator_profile'):
            return HttpResponseForbidden("Nincs jogosultságod lezárni ezt a gyakorlatot.")

        approver = getattr(application.job_offer, 'approved_by', None)
        responsible_coordinator = getattr(application.job_offer, 'coordinator', None)
        allowed = False

        for authority_user in [approver, responsible_coordinator]:
            if not authority_user:
                continue
            if request.user == authority_user:
                allowed = True
                break

            authority_profile = getattr(authority_user, 'coordinator_profile', None)
            if authority_profile and request.user.coordinator_profile in authority_profile.delegates.all():
                allowed = True
                break

        if approver is None and responsible_coordinator is None:
            # Ha sem jóváhagyó, sem felelős koordinátor nincs rendelve (ritka eset),
            # marad az általános koordinátori jogosultság.
            allowed = True

        if not allowed:
            messages.error(request, "Nincs jogosultságod a gyakorlat lezárására (nem te vagy a jóváhagyó, illetve nem vagy a delegáltja).")
            return redirect(COORDINATOR_INTERNSHIP_LOGS_URL_NAME, application_id=application_id)

        comment = request.POST.get('coordinator_comment', '')
        closure_reason = request.POST.get('closure_reason', '')

        application.coordinator_approved = True
        application.coordinator_approved_at = timezone.now()
        application.coordinator_comment = comment
        application.closure_reason = closure_reason
        application.save()

        # Értesítjük a hallgatót és a cég kapcsolattartóját e-mailben (ha van beállítva cím).
        student_email = getattr(application.student.user, 'email', None)
        employer_user = getattr(application.job_offer.company, 'user', None)
        employer_email = getattr(employer_user, 'email', None) if employer_user else None

        subject = f"Gyakorlat lezárva: {application.job_offer.title}"
        student_notification = (
            f"Tisztelt {application.student.user.first_name},\n\n"
            f"A(z) '{application.job_offer.title}' gyakorlati jelentkezésedet a koordinátor véglegesítette.\n"
            f"Megjegyzés: {comment}\n\n"
            "Köszönjük,\nEdu_Jobs csapata"
        )

        employer_notification = (
            f"Tisztelt {application.job_offer.company.company_name},\n\n"
            f"A(z) '{application.job_offer.title}' pozícióhoz kapcsolódó gyakorlati napló véglegesítésre került a koordinátor által.\n"
            f"Hallgató: {application.student.user.get_full_name()} ({application.student.user.username})\n"
            f"Megjegyzés: {comment}\n\n"
            "Köszönjük,\nEdu_Jobs csapata"
        )

        # Nem küldünk tényleges e-mailt a fejlesztői/próba környezetben.
        # Helyette naplózzuk, hogy milyen értesítések történnének (simulált).
        logger = logging.getLogger(__name__)
        if student_email:
            logger.info('Simulated notification to student %s: %s', student_email, subject)
            logger.debug('Student notification content: %s', student_notification)
        if employer_email:
            logger.info('Simulated notification to employer %s: %s', employer_email, subject)
            logger.debug('Employer notification content: %s', employer_notification)

        messages.success(request, "A szakmai gyakorlati napló sikeresen lezárva és hitelesítve lett!")
        return redirect(COORDINATOR_INTERNSHIP_LOGS_URL_NAME, application_id=application_id)


class InternshipLogPDFPrintView(LoginRequiredMixin, View):
    """
    "PDF generáló" / Nyomtatható nézet a szakmai gyakorlati naplóhoz.
    CSS Media Print segítségével tiszta A4-es dokumentum formázással.
    Biztonsági validációt végez: ellenőrzi a session aktívitását és a felhasználó jogosultságait.
    """
    def get(self, request, application_id):
        # Explicit session ellenőrzés: ha lejárt, hitelesítés nélkül nem nyomtathat
        if not request.user.is_authenticated:
            return HttpResponseForbidden("Hitelesítésed lejárt! Kérjük, jelentkezz be újra a nyomtatáshoz.")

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

        if is_student:
            return_to_log_url = reverse(STUDENT_INTERNSHIP_LOGS_URL_NAME, kwargs={'application_id': application.id})
        elif is_employer:
            return_to_log_url = reverse('internships:employer_internship_logs', kwargs={'application_id': application.id})
        else:
            return_to_log_url = reverse(COORDINATOR_INTERNSHIP_LOGS_URL_NAME, kwargs={'application_id': application.id})

        logs = InternshipLog.objects.filter(application=application).order_by('date')
        total_hours = sum(log.hours_worked for log in logs)
        has_logs = logs.exists()
        all_student_signed = has_logs and not logs.filter(student_signed=False).exists()
        all_employer_signed = has_logs and not logs.filter(employer_signed=False).exists()

        # PDF fájlnév: neptunkód__Edu_Jobs__datetime.pdf
        neptun_code = application.student.user.username.upper()
        pdf_timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
        pdf_filename = f"{neptun_code}__Edu_Jobs__{pdf_timestamp}.pdf"

        context = {
            'application': application,
            'logs': logs,
            'has_logs': has_logs,
            'all_student_signed': all_student_signed,
            'all_employer_signed': all_employer_signed,
            'total_hours': total_hours,
            'required_hours': application.student.required_internship_hours,
            'current_date': timezone.now(),
            'return_to_log_url': return_to_log_url,
        }

        response = render(request, 'internships/internship_log_print.html', context)
        # PDF letöltési nevet állítunk be: a böngésző "Mentés PDF-ként" opción ezt használja
        response['Content-Disposition'] = f'inline; filename="{pdf_filename}"'
        return response


# Koordinátori kérelmek kezelése

class VolunteerAsCoordinatorView(CoordinatorRequiredMixin, View):
    """
    Koordinátor vállalhatja egy JobOffer koordinálását.
    Létrejön egy pending státuszú CoordinatorRequest, amely értesítésre vár.
    """
    def post(self, request, pk):
        job_offer = get_object_or_404(JobOffer, pk=pk)

        # Ellenőrzés: van-e már koordinátora?
        if job_offer.coordinator:
            messages.error(request, "Ennek a pozíciónak már van koordinátora.")
            return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)

        # Ellenőrzés: van-e már pending kérelme ennek a koordinátornak?
        existing_request = CoordinatorRequest.objects.filter(
            job_offer=job_offer,
            requester=request.user,
            status=CoordinatorRequest.StatusChoices.PENDING
        ).exists()

        if existing_request:
            messages.warning(request, "Már létezik függőben lévő kérelmed erre a pozícióra.")
            return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)

        # Létrehozzuk a kérelmet
        CoordinatorRequest.objects.create(
            job_offer=job_offer,
            requester=request.user,
            current_reviewer=request.user,  # Kezdetben saját magát értesíti, de ez lehet más is
            status=CoordinatorRequest.StatusChoices.PENDING
        )

        messages.success(request, "Kérelmedet sikeresen elküldted. Az értesítést láthatod a dashboardon.")
        return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)


class AcceptCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    A koordinátor elfogadja a saját kérelmét vagy egy továbbított kérelmet.
    A job_offer.coordinator mező beállításra kerül, a kérelem státusza ACCEPTED lesz.
    Minden egyéb pending kérelem erre a pozícióra automatikusan WITHDRAWN-né válik ("elkelt").
    """
    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a current_reviewer fogadhatja el
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod elfogadni ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem pending állapotban van-e?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Elfogadás: beállítjuk a koordinátort
        job_offer = coord_request.job_offer
        job_offer.coordinator = coord_request.requester
        job_offer.save()

        # Státusz frissítése
        coord_request.status = CoordinatorRequest.StatusChoices.ACCEPTED
        coord_request.resolved_at = timezone.now()
        coord_request.save()

        # Minden egyéb pending kérelem erre a pozícióra "elkelt" státuszt kap
        CoordinatorRequest.objects.filter(
            job_offer=job_offer,
            status=CoordinatorRequest.StatusChoices.PENDING
        ).exclude(pk=coord_request.pk).update(
            status=CoordinatorRequest.StatusChoices.WITHDRAWN,
            resolved_at=timezone.now()
        )

        messages.success(request, f"Sikeresen elfogadtad a kérelmet! {coord_request.requester.get_full_name() or coord_request.requester.username} lett a pozíció koordinátora.")
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class RejectCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    A koordinátor elutasítja a kérelmet indoklással.
    """
    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a current_reviewer utasíthatja el
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod elutasítani ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem pending állapotban van-e?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Indoklás kötelező
        rejection_reason = request.POST.get('rejection_reason', '').strip()
        if not rejection_reason:
            messages.error(request, "Az elutasításhoz kötelező indoklást megadni.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Elutasítás
        coord_request.status = CoordinatorRequest.StatusChoices.REJECTED
        coord_request.rejection_reason = rejection_reason
        coord_request.resolved_at = timezone.now()
        coord_request.save()

        messages.success(request, "Kérelmet sikeresen elutasítottad.")
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class ForwardCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    A koordinátor továbbítja a kérelmet egy másik koordinátornak.
    A current_reviewer mező frissítésre kerül, a státusz FORWARDED lesz egy pillanatra,
    majd újra PENDING, hogy az új reviewer dönthessen róla.
    """
    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a current_reviewer továbbíthatja
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod továbbítani ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem pending állapotban van-e?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Új reviewer kiválasztása (user_id)
        new_reviewer_id = request.POST.get('new_reviewer')
        forward_reason = request.POST.get('forward_reason', '').strip()

        if not new_reviewer_id:
            messages.error(request, "Válassz ki egy koordinátort, akinek továbbítod a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        user_model = get_user_model()
        try:
            new_reviewer = user_model.objects.get(pk=new_reviewer_id)

            # Ellenőrzés: az új reviewer koordinátor-e?
            if not hasattr(new_reviewer, 'coordinator_profile'):
                messages.error(request, "A kiválasztott felhasználó nem koordinátor.")
                return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        except user_model.DoesNotExist:
            messages.error(request, "A kiválasztott koordinátor nem található.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Továbbítás
        coord_request.current_reviewer = new_reviewer
        coord_request.rejection_reason = f"Továbbítva: {forward_reason}" if forward_reason else "Továbbítva"
        coord_request.status = CoordinatorRequest.StatusChoices.PENDING  # Marad pending, csak új reviewer
        coord_request.save()

        messages.success(request, f"Kérelmet sikeresen továbbítottad {new_reviewer.get_full_name() or new_reviewer.username} koordinátornak.")
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)
