import logging
import random

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.db import (
    IntegrityError,
    models,
    transaction,
)
from django.db.models import (
    Count,
    Exists,
    Max,
    OuterRef,
    Q,
    Subquery,
)
from django.http import (
    FileResponse,
    HttpResponseForbidden,
    JsonResponse,
)
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.urls import (
    reverse,
    reverse_lazy,
)
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.safestring import mark_safe
from django.views.decorators.csrf import csrf_exempt
from django.views.generic import (
    CreateView,
    ListView,
    UpdateView,
    View,
)

from accounts.models import (
    CompanyProfile,
    CoordinatorProfile,
    DegreeLevel,
    Region,
    StudentProfile,
    StudyProgram,
)

from .forms import (
    ApplicationStatusUpdateForm,
    CompanyOnboardingForm,
    CompanyTransferForm,
    CoordinatorDelegationForm,
    InternshipLogForm,
    JobOfferForm,
    JobOfferTransferForm,
)
from .models import (
    IT_JOB_KEYWORDS,
    IT_PROGRAM_KEYWORDS,
    Application,
    CompanyOnboarding,
    CoordinatorRequest,
    InternshipLog,
    JobOffer,
    JobOfferInvitation,
    Notification,
    Semester,
)
from .notifications import create_notification
from .utils import generate_protected_pdf

COORDINATOR_DASHBOARD_URL_NAME = "internships:coordinator_dashboard"
COORDINATOR_INTERNSHIP_LOGS_URL_NAME = "internships:coordinator_internship_logs"
COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG = "Ez a kérelem már nem feldolgozható."
EMPLOYER_INTERNSHIP_LOGS_URL_NAME = "internships:employer_internship_logs"
EMPLOYER_PROFILE_DETAIL_URL_NAME = "companies:employer_profile_detail"
JOBOFFER_LIST_URL_NAME = "internships:joboffer_list"
STUDENT_INTERNSHIP_LOGS_URL_NAME = "internships:student_internship_logs"
COMPANY_APPLICANT_OVERVIEW_URL_NAME = "internships:company_applicant_overview"
COMPANY_WORKLOG_OVERVIEW_URL_NAME = "internships:company_worklog_overview"
COMPANY_CLOSED_WORKLOG_OVERVIEW_URL_NAME = "internships:company_closed_worklog_overview"
JOBOFFER_APPLICANTS_URL_NAME = "internships:joboffer_applicants"
STUDENT_APPLICATION_LIST_URL_NAME = "internships:student_application_list"
MODERATION_DETAIL_URL_NAME = "internships:moderation_detail"
MODERATION_LIST_URL_NAME = "internships:moderation_list"
JOBOFFER_DETAIL_URL_NAME = "internships:joboffer_detail"
COORDINATOR_ONBOARDING_LIST_URL_NAME = "internships:coordinator_onboarding_list"
JOB_OFFER_MODERATION_REDIRECT_URL = MODERATION_LIST_URL_NAME

ACTIVE_REVIEW_APPLICATION_STATUSES = [
    Application.StatusChoices.PENDING,
    Application.StatusChoices.CALLED,
    Application.StatusChoices.RESERVED,
]


def is_coordinator_authorized_for_application(user, application):
    """
    hu: Ellenőrzi, hogy a koordinátor jogosult-e kezelni az adott jelentkezést (gyakorlatot).
        Figyelembe veszi a rekurzív (láncolt) delegálást is.
    en: Checks if the coordinator is authorized to manage the given application (internship).
        Takes recursive (chained) delegation into account.
    """
    if not hasattr(user, "coordinator_profile"):
        return False

    approver = getattr(application.job_offer, "approved_by", None)
    responsible_coordinator = getattr(application.job_offer, "coordinator", None)

    # Az összes rendelt felelőst és azok rekurzív delegáltjait ellenőrizzük
    # We check all assigned responsible persons and their recursive delegates
    authorities = []
    if responsible_coordinator:
        authorities.append(responsible_coordinator)
    if approver:
        authorities.append(approver)

    if not authorities:
        return False

    for auth_user in authorities:
        if user == auth_user:
            return True
        auth_profile = getattr(auth_user, "coordinator_profile", None)
        if auth_profile and user.coordinator_profile in auth_profile.get_recursive_delegates():
            return True

    return False



class CompanyRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    hu: Csak cégek számára engedélyezett hozzáférés.
    en: Access allowed only for companies.
    """

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == "company"


class CompanyOrCoordinatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    hu: Megengedi a hozzáférést cégeknek és koordinátoroknak (és superusernek).
    en: Allows access for companies and coordinators (and superusers).
    """

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return self.request.user.user_type.code in ["company", "coordinator"] or self.request.user.is_superuser


class StudentRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    hu: Csak hallgatók számára engedélyezett hozzáférés.
    en: Access allowed only for students.
    """

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == "student"


class CoordinatorRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    hu: Csak koordinátorok számára engedélyezett hozzáférés.
    en: Access allowed only for coordinators.
    """

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == "coordinator"


class CanBrowseInternshipsMixin(LoginRequiredMixin, UserPassesTestMixin):
    """
    hu: Megengedi a böngészést diákoknak, koordinátoroknak és adminoknak.
    en: Allows browsing for students, coordinators and admins.
    """

    def test_func(self):
        if not self.request.user.is_authenticated:
            return False
        return self.request.user.user_type.code in ["student", "coordinator"] or self.request.user.is_superuser


# Céges hirdetéskezelés  # Corporate internship management


class JobOfferListView(CompanyRequiredMixin, ListView):
    model = JobOffer
    template_name = "internships/joboffer_list.html"
    context_object_name = "job_offers"

    def get_queryset(self):
        return JobOffer.objects.filter(company=self.request.user.company_profile).order_by("-created_at")


class CompanyApplicantOverviewView(CompanyRequiredMixin, ListView):
    model = JobOffer
    template_name = "internships/company_applicant_overview.html"
    context_object_name = "job_offers"

    def get_queryset(self):
        return (
            JobOffer.objects.filter(company=self.request.user.company_profile, is_approved=True)
            .annotate(
                application_count=Count("applications", distinct=True),
                review_count=Count(
                    "applications",
                    filter=Q(applications__status__in=ACTIVE_REVIEW_APPLICATION_STATUSES),
                    distinct=True,
                ),
                accepted_count=Count(
                    "applications",
                    filter=Q(applications__status=Application.StatusChoices.ACCEPTED),
                    distinct=True,
                ),
                latest_application_at=Max("applications__created_at"),
            )
            .order_by("-review_count", "-latest_application_at", "-created_at")
        )


class CompanyWorklogOverviewView(CompanyRequiredMixin, ListView):
    model = Application
    template_name = "internships/company_worklog_overview.html"
    context_object_name = "applications"

    def get_queryset(self):
        return (
            Application.objects.filter(
                job_offer__company=self.request.user.company_profile,
                status=Application.StatusChoices.ACCEPTED,
                coordinator_approved=False,
            )
            .select_related("student__user", "job_offer")
            .annotate(
                log_count=Count("internship_logs", distinct=True),
                pending_log_count=Count(
                    "internship_logs",
                    filter=Q(
                        internship_logs__student_signed=True,
                        internship_logs__employer_signed=False,
                    ),
                    distinct=True,
                ),
                latest_log_at=Max("internship_logs__updated_at"),
                latest_pending_signature_at=Max(
                    "internship_logs__student_signed_at",
                    filter=Q(
                        internship_logs__student_signed=True,
                        internship_logs__employer_signed=False,
                    ),
                ),
            )
            .order_by(
                "-pending_log_count",
                "-latest_pending_signature_at",
                "-latest_log_at",
                "student__user__username",
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["show_closed_only"] = False
        return context


class CompanyClosedWorklogOverviewView(CompanyRequiredMixin, ListView):
    model = Application
    template_name = "internships/company_worklog_overview.html"
    context_object_name = "applications"

    def get_queryset(self):
        return (
            Application.objects.filter(
                job_offer__company=self.request.user.company_profile,
                status=Application.StatusChoices.ACCEPTED,
                coordinator_approved=True,
            )
            .select_related("student__user", "job_offer")
            .annotate(
                log_count=Count("internship_logs", distinct=True),
                pending_log_count=Count(
                    "internship_logs",
                    filter=Q(
                        internship_logs__student_signed=True,
                        internship_logs__employer_signed=False,
                    ),
                    distinct=True,
                ),
                latest_log_at=Max("internship_logs__updated_at"),
                latest_pending_signature_at=Max(
                    "internship_logs__student_signed_at",
                    filter=Q(
                        internship_logs__student_signed=True,
                        internship_logs__employer_signed=False,
                    ),
                ),
            )
            .order_by(
                "-coordinator_approved_at",
                "-latest_log_at",
                "student__user__username",
            )
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["show_closed_only"] = True
        return context


class JobOfferCreateView(CompanyRequiredMixin, CreateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = "internships/joboffer_form.html"
    success_url = reverse_lazy(JOBOFFER_LIST_URL_NAME)

    def form_valid(self, form):
        form.instance.company = self.request.user.company_profile
        response = super().form_valid(form)

        # Értesítés minden koordinátornak az új hirdetésről
        # Notify all coordinators about the new ad
        coordinators = get_user_model().objects.filter(user_type__code="coordinator")
        for coord in coordinators:
            create_notification(
                recipient=coord,
                title="Új hirdetés moderálásra vár",
                message=(
                    f"A(z) {self.request.user.company_profile.company_name} "
                    f"új hirdetést hozott létre: '{form.instance.title}'."
                ),
                category="warning",
                link=reverse(MODERATION_DETAIL_URL_NAME, kwargs={"pk": form.instance.pk}),
            )

        messages.success(self.request, "Az álláshirdetés sikeresen létrehozva!")
        return response


class JobOfferUpdateView(CompanyRequiredMixin, UpdateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = "internships/joboffer_form.html"
    success_url = reverse_lazy(JOBOFFER_LIST_URL_NAME)

    def get_queryset(self):
        # Csak a saját pozícióit szerkesztheti
        # Can only edit own positions
        return JobOffer.objects.filter(company=self.request.user.company_profile)

    def form_valid(self, form):
        job_offer = self.get_object()
        has_applications = Application.objects.filter(job_offer=job_offer).exists()
        # HU: Ha a hirdetés elutasított (nem aktív és nincs jóváhagyva)
        # EN: If the job offer is rejected (not active and not approved)
        is_rejected = not job_offer.is_active and not job_offer.is_approved

        if has_applications or is_rejected:
            if has_applications:
                # 1. Lekérjük a "függőben" jelentkezéseket
                # 1. We request pending applications
                pending_apps = Application.objects.filter(
                    job_offer=job_offer, status=Application.StatusChoices.PENDING
                )

                # Üzenet beállítása
                # Message settings
                for app in pending_apps:
                    app.status = Application.StatusChoices.MODIFIED_OFFER
                    app.rejection_reason = (
                        "A hirdetés feltételei jelentősen módosultak, ezért a korábbi jelentkezésed "
                        "automatikusan visszavonásra került. Kérjük, vizsgáld felül az új feltételeket, "
                        "és ha még mindig aktuális, jelentkezz újra az új hirdetésre!"
                    )
                    app.save()

                    # Értesítés a hallgatónak
                    # Notification to student
                    create_notification(
                        recipient=app.student.user,
                        title="Jelentkezés visszavonva (Hirdetés módosult)",
                        message=(
                            f"A(z) '{job_offer.title}' hirdetés jelentősen módosult, ezért jelentkezésedet "
                            f"a rendszer visszavonta. Kérjük, nézd meg az új feltételeket!"
                        ),
                        category="warning",
                        link=reverse(JOBOFFER_DETAIL_URL_NAME, kwargs={"pk": job_offer.pk}),
                    )

            # 3. Eredeti modell visszaállítása memóriában az eredeti állapotra a form mentése előtt,
            # hogy az adatbázisban is érintetlen maradjon az archiváláshoz/elutasítva spóroláshoz.
            # 3. Restore the original model in memory to its original state before saving the form
            # so that it remains intact in the database for archive/rejection tracking.
            old_job_offer = JobOffer.objects.get(pk=job_offer.pk)
            old_job_offer.is_active = False
            old_job_offer.save()

            # 4. Új pozíció létrehozása az űrlap adatai alapján
            # 4. Create a new position based on the form data
            new_job_offer = form.save(commit=False)
            new_job_offer.pk = (
                None  # Új bejegyzés létrehozása az adatbázisban  # Trigger a new insertion in the database
            )
            new_job_offer.is_active = True
            new_job_offer.is_approved = False  # Újra jóvá kell hagyni  # Must be approved again
            new_job_offer.approved_by = None
            new_job_offer.approved_at = None
            new_job_offer.save()

            # Értesítés a koordinátoroknak (mint az új létrehozásnál)
            # Notify coordinators (as in create view)
            coordinators = get_user_model().objects.filter(user_type__code="coordinator")
            for coord in coordinators:
                create_notification(
                    recipient=coord,
                    title="Új hirdetés (módosítás/újraküldés) moderálásra vár",
                    message=(
                        f"A(z) {self.request.user.company_profile.company_name} "
                        f"új hirdetést küldött be: '{new_job_offer.title}'."
                    ),
                    category="warning",
                    link=reverse(MODERATION_DETAIL_URL_NAME, kwargs={"pk": new_job_offer.pk}),
                )

            if has_applications:
                msg = (
                    "A hirdetésen már voltak jelentkezők, így azt archiváltuk és lejelentkeztettük őket. "
                    "Egy teljesen új hirdetést hoztunk létre az adataiddal, ami koordinátori jóváhagyásra vár."
                )
            else:
                msg = (
                    "Mivel ez a hirdetés korábban elutasított állapotban volt, nem felülírtuk, "
                    "hanem egy teljesen új hirdetést hoztunk létre, ami újra koordinátori jóváhagyásra vár."
                )

            messages.warning(self.request, msg)
            return redirect(self.success_url)

        messages.success(self.request, "Az álláshirdetés sikeresen frissítve!")
        return super().form_valid(form)


# Diák jelentkezése  # Student application


class ApplicationCreateView(StudentRequiredMixin, View):
    """
    hu: Diák egy kattintással jelentkezik egy meglévő, aktív hirdetésre.
    en: Students apply for an existing, active job posting with a single click.
    """

    def post(self, request, pk):
        fallback_url = reverse("accounts:student_profile_edit")
        next_url = request.META.get("HTTP_REFERER", fallback_url)
        current_semester = Semester.objects.filter(is_current=True).first()

        if settings.REQUIRE_ACTIVE_SEMESTER and not current_semester:
            messages.error(
                request,
                "Jelenleg nincs aktív jelentkezési időszak (szemeszter) a rendszerben.",
            )
            return redirect(next_url)

        job_offer = get_object_or_404(JobOffer, pk=pk, is_active=True)
        student_profile = request.user.student_profile

        if student_profile.has_active_internship:
            messages.error(
                request,
                "Jelenleg van egy folyamatban lévő (elfogadott) szakmai gyakorlatod! "
                "Amíg az nincs lezárva vagy nem teljesítetted az óraszámot, nem jelentkezhetsz további állásokra.",
            )
            return redirect(next_url)

        # Ellenőrizzük a határokat az aktuális félévre
        # Check the limits for the current semester
        # PENDING, CALLED, RESERVED
        # státuszok mind "aktív" jelentkezésnek számítanak
        # all statuses count as "active" applications
        active_apps = 0
        if current_semester:
            active_apps = Application.objects.filter(
                student=student_profile,
                semester=current_semester,
                status__in=[
                    Application.StatusChoices.PENDING,
                    Application.StatusChoices.CALLED,
                    Application.StatusChoices.RESERVED,
                ],
            ).count()
        else:
            active_apps = Application.objects.filter(
                student=student_profile,
                status__in=[
                    Application.StatusChoices.PENDING,
                    Application.StatusChoices.CALLED,
                    Application.StatusChoices.RESERVED,
                ],
            ).count()

        if active_apps >= settings.MAX_ACTIVE_APPLICATIONS:
            messages.error(
                request,
                f"Elérted a maximálisan megengedett aktív jelentkezések számát ({settings.MAX_ACTIVE_APPLICATIONS}).",
            )
            return redirect(next_url)

        try:
            Application.objects.create(student=student_profile, job_offer=job_offer, semester=current_semester)
            # Értesítés a cégnek
            # Notification to company
            create_notification(
                recipient=job_offer.company.user,
                title="Új jelentkezés érkezett",
                message=(
                    f"Új jelentkezés érkezett a(z) '{job_offer.title}' pozícióra "
                    f"{request.user.get_full_name() or request.user.username} hallgatótól."
                ),
                category="info",
                link=reverse("internships:joboffer_applicants", kwargs={"pk": job_offer.pk}),
            )
            messages.success(request, f"Sikeresen jelentkeztél a(z) {job_offer.title} pozícióra!")
        except IntegrityError:
            messages.warning(request, "Erre az állásra már korábban leadtad a jelentkezésedet!")

        # Visszairányítunk oda, ahonnan a kérés jött (HTTP_REFERER), vagy a profilhoz
        # We redirect back to where the request came from (HTTP_REFERER) or to the profile.
        return redirect(next_url)


class StudentBrowseView(CompanyOrCoordinatorRequiredMixin, ListView):
    """
    hu: Keresőoldal cégeknek és koordinátoroknak: Hallgatói profilok böngészése, szűrése és kiajánlása.
    en: Search page for companies and coordinators: Browse, filter and recommend student profiles.
    """

    model = StudentProfile
    template_name = "internships/student_browse.html"
    context_object_name = "students"
    paginate_by = 12
    company_jobs = None

    def get_queryset(self):
        queryset = StudentProfile.objects.select_related("user", "study_program", "degree_level").order_by(
            "user__last_name", "user__first_name"
        )

        current_semester = Semester.objects.filter(is_current=True).first()

        # 1. Jogosultság alapú alapadatok
        # 1. Permission based base data
        user = self.request.user
        is_company = user.user_type.code == "company"

        if is_company:
            company = user.company_profile
            self.company_jobs = JobOffer.objects.filter(company=company, is_active=True, is_approved=True)

            it_job_filter = Q()
            for kw in IT_JOB_KEYWORDS:
                it_job_filter |= Q(title__icontains=kw)

            is_it_company = self.company_jobs.filter(it_job_filter).exists()
        else:
            # Koordinátor vagy admin esetén minden jóváhagyott pozíciót láthatunk kiajánláshoz
            # For coordinators or admins, we can see all approved positions for recommendations
            self.company_jobs = JobOffer.objects.filter(is_active=True, is_approved=True)
            # A koordinátoroknak nem akarunk alapértelmezett szakos szűrést (látniuk kell mindenkit)
            # We don't want default program filtering for coordinators (they should see everyone)
            is_it_company = None
            company = None

        # Ha a felhasználó nem kért konkrét szűrést, és nem az "összes" nézetet akarja
        # If the user didn't ask for a specific filter and doesn't want the "all" view
        # IT szűrés (matchmaking)
        queryset = self._apply_it_matchmaking(queryset, is_it_company)

        # 2. Elérhetőség és céges interakciók annotálása
        # 2. Annotating availability and company interactions
        if current_semester:
            # Megnézzük, van-e elfogadott jelentkezése ebben a félévben bárhol
            # Check if they have an accepted application anywhere this semester
            queryset = queryset.annotate(
                is_occupied=Count(
                    "applications",
                    filter=Q(
                        applications__semester=current_semester,
                        applications__status=Application.StatusChoices.ACCEPTED,
                    ),
                )
            )

        # Saját cégünkkel való kapcsolat (Jelentkezett-e már hozzánk, vagy elutasítottuk-e)
        # Itt egy al-lekérdezéssel megnézzük a legmagasabb státuszt amit nálunk ért el
        # Relationship with our own company (Applied to us or rejected by us)
        # Here we use a sub-query to see the highest status you have achieved with us
        my_app_subquery = (
            Application.objects.filter(
                student=OuterRef("pk"),
                job_offer__company=company,
                semester=current_semester,
            )
            .order_by("-created_at")
            .values("status")[:1]
        )

        queryset = queryset.annotate(my_interaction_status=Subquery(my_app_subquery))

        if is_company:
            # Értesítések (pings) annotálása: ez a cég értesítette-e ma?
            # Annotating notifications (pings): did this company notify them today?
            is_notified_subquery = Notification.objects.filter(
                recipient=OuterRef("user"),
                title="Egy cég érdeklődik Ön iránt!",
                message__icontains=company.company_name,
                created_at__date=timezone.now().date(),
            )
            queryset = queryset.annotate(is_notified_today=Exists(is_notified_subquery))
        elif user.user_type.code == "coordinator":
            # Koordinátor látja, ha bárki értesítette (vagy kiajánlotta) ma a diákot
            # Coordinator sees if anyone notified (or recommended) the student today
            queryset = queryset.annotate(
                is_notified_today=Exists(
                    Notification.objects.filter(
                        recipient=OuterRef("user"),
                        created_at__date=timezone.now().date(),
                    )
                )
            )
        else:
            queryset = queryset.annotate(is_notified_today=Exists(Notification.objects.none()))

        # 3. Manuális szűrések
        # 3. Manual filters
        q = self.request.GET.get("q", "").strip()
        if q:
            queryset = queryset.filter(
                Q(user__first_name__icontains=q)
                | Q(user__last_name__icontains=q)
                | Q(user__username__icontains=q)
                | Q(bio__icontains=q)
            )

        program = self.request.GET.get("program")
        if program:
            queryset = queryset.filter(study_program_id=program)

        degree = self.request.GET.get("degree")
        if degree:
            queryset = queryset.filter(degree_level_id=degree)

        return queryset

    def _apply_it_matchmaking(self, queryset, is_it_company):
        """
        hu: IT-relevancia alapú előszűrés (matchmaking).
        en: IT relevance-based pre-filtering (matchmaking).
        """
        show_all = self.request.GET.get("all") == "1"
        has_search_or_filter = self.request.GET.get("program") or self.request.GET.get("q")

        if not show_all and not has_search_or_filter and is_it_company is not None:
            it_student_filter = Q()
            for kw in IT_PROGRAM_KEYWORDS:
                it_student_filter |= Q(study_program__name__icontains=kw)

            if is_it_company:
                return queryset.filter(it_student_filter)
            else:
                return queryset.exclude(it_student_filter)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        # 1. Alap szűrő: Csak olyan szakok és szintek, amikhez tartozik diák
        # 1. Base filter: Only programs and degrees that have students
        program_qs = StudyProgram.objects.filter(studentprofile__isnull=False).distinct()
        degree_qs = DegreeLevel.objects.filter(studentprofile__isnull=False).distinct()

        # 2. Relevancia szűrés a legördülőre is (hogy ne legyen zavaró)
        # 2. Relevance filtering for the dropdown as well (to avoid confusion)
        it_job_filter = Q()
        for kw in IT_JOB_KEYWORDS:
            it_job_filter |= Q(title__icontains=kw)

        is_it_company = False
        user = self.request.user
        if user.user_type.code == "company":
            company_profile = getattr(user, "company_profile", None)
            if company_profile:
                is_it_company = (
                    JobOffer.objects.filter(company=company_profile, is_active=True, is_approved=True)
                    .filter(it_job_filter)
                    .exists()
                )

        show_all = self.request.GET.get("all") == "1"
        if not show_all and is_it_company:
            # Ha IT cég, csak az IT szakokat mutassuk alapból a legördülőben is
            # If IT company, only show IT programs by default in the dropdown
            it_student_filter = Q()
            for kw in IT_PROGRAM_KEYWORDS:
                it_student_filter |= Q(name__icontains=kw)
            program_qs = program_qs.filter(it_student_filter)

        context["study_programs"] = program_qs.order_by("name")
        context["degree_levels"] = degree_qs.order_by("name")
        context["show_all"] = show_all
        context["is_it_company"] = is_it_company
        context["company_jobs"] = getattr(self, "company_jobs", JobOffer.objects.none())

        # Szakmai gyakorlati kvóta kiszámítása (Összes aktív pozíció száma)
        # Internship quota calculation (Total number of active positions)
        if user.user_type.code == "company":
            # hu: self.company_jobs már be van állítva a get_queryset-ben
            # en: Use self.company_jobs already fetched in get_queryset
            total_open_slots = (
                (self.company_jobs.aggregate(total=models.Sum("available_positions"))["total"] or 0)
                if self.company_jobs
                else 0
            )
        else:
            # Korlátlan kiajánlás koordinátoroknak
            # Unlimited recommendation for coordinators
            total_open_slots = 999

            # Koordinátoroknak átadjuk a cégeket is a választáshoz
            # Coordinators are also given the companies to choose from
            context["all_approved_jobs"] = JobOffer.objects.filter(is_active=True, is_approved=True).select_related(
                "company"
            )

        context["total_open_slots"] = total_open_slots
        context["search_query"] = self.request.GET.get("q", "")
        context["selected_program"] = self.request.GET.get("program")
        context["selected_degree"] = self.request.GET.get("degree")
        context["status_choices"] = Application.StatusChoices
        context["is_coordinator"] = user.user_type.code == "coordinator"

        return context

    def post(self, request):
        """
        hu: Tömeges értesítés küldése a kiválasztott diákoknak. (Vagy kiajánlás koordinátor által)
        en: Sending bulk notifications to selected students. (Or recommendation by coordinator)
        """
        student_ids = request.POST.getlist("selected_students")
        job_offer_id = request.POST.get("job_offer_id")

        if not student_ids:
            messages.warning(request, "Nem választottál ki egyetlen diákot sem!")
            return redirect(request.path)

        user = request.user
        is_coordinator = user.user_type.code == "coordinator"

        if is_coordinator:
            notified_count = self._handle_coordinator_recommendation(request, student_ids, job_offer_id)
        else:
            notified_count = self._handle_company_outreach(request, student_ids)

        if notified_count > 0:
            # Visszairányítás a jelenlegi szűrések megtartásával
            # Redirect back with current filters preserved
            redirect_url = request.path
            if request.GET:
                redirect_url += "?" + request.GET.urlencode()
            return redirect(redirect_url)

        return redirect(request.path)

    def _handle_coordinator_recommendation(self, request, student_ids, job_offer_id):
        if not job_offer_id:
            messages.error(
                request,
                "Koordinátorként ki kell választania a célpozíciót a kiajánláshoz!",
            )
            return 0

        job_offer = get_object_or_404(JobOffer, pk=job_offer_id)
        notified_count = 0

        for s_id in student_ids:
            try:
                student = StudentProfile.objects.select_related("user").get(pk=s_id)
                # HU: Kiajánlás (meghívás + értesítés)  # EN: Recommendation (invitation + notification)
                JobOfferInvitation.objects.get_or_create(
                    job_offer=job_offer,
                    student=student,
                    defaults={
                        "invited_by": request.user,
                        "message": (
                            f"A(z) {request.user.get_full_name() or request.user.username} "
                            f"koordinátor javasolja Önnek ezt a pozíciót."
                        ),
                    },
                )

                # Értesítés a diáknak
                # Notification to the student
                create_notification(
                    recipient=student.user,
                    title="Pozíció kiajánlás koordinátortól!",
                    message=(
                        f"{request.user.get_full_name() or request.user.username} koordinátor figyelmébe "
                        f"ajánlja a(z) {job_offer.company.company_name} - {job_offer.title} pozícióját."
                    ),
                    category="success",
                    link=reverse(JOBOFFER_DETAIL_URL_NAME, kwargs={"pk": job_offer.pk}),
                )

                # Értesítés a cégnek
                # Notification to the company
                create_notification(
                    recipient=job_offer.company.user,
                    title="Hallgató kiajánlva koordinátor által!",
                    message=(
                        f"{request.user.get_full_name() or request.user.username} koordinátor kiajánlotta "
                        f"{student.user.get_full_name() or student.user.username} hallgatót az Ön "
                        f"{job_offer.title} hirdetésére."
                    ),
                    category="info",
                    link=reverse(JOBOFFER_APPLICANTS_URL_NAME, kwargs={"pk": job_offer.pk}),
                )
                notified_count += 1
            except StudentProfile.DoesNotExist:
                continue

        messages.success(
            request,
            f"Sikeresen kiajánlott {notified_count} hallgatót a(z) {job_offer.title} pozícióra.",
        )
        return notified_count

    def _handle_company_outreach(self, request, student_ids):
        company = request.user.company_profile
        notified_count = 0

        for s_id in student_ids:
            try:
                student = StudentProfile.objects.select_related("user").get(pk=s_id)
                create_notification(
                    recipient=student.user,
                    title="Egy cég érdeklődik Ön iránt!",
                    message=(
                        f"A(z) {company.company_name} megtekintette az Ön profilját, és szeretné, "
                        f"ha megtekintené nyitott szakmai gyakorlati pozícióikat."
                    ),
                    category="info",
                    link=reverse(EMPLOYER_PROFILE_DETAIL_URL_NAME, kwargs={"pk": company.pk}),
                )
                notified_count += 1
            except StudentProfile.DoesNotExist:
                continue

        messages.success(request, f"Sikeresen értesített {notified_count} hallgatót!")
        return notified_count


class StudentJobOfferListView(CanBrowseInternshipsMixin, ListView):
    """
    hu: A diák keresőoldala: Összes aktív álláshirdetés listázása keresési és szűrési lehetőséggel.
    en: Student search page: List of all active job advertisements with search and filter options.
    """

    model = JobOffer
    template_name = "internships/joboffer_browse.html"
    context_object_name = "job_offers"
    paginate_by = 12

    def get_queryset(self):
        # Alapból az aktív és jóváhagyott pozíciók,
        # VAGY amikre a hallgatónak már van "Elfogadva" státuszú jelentkezése
        # (hogy lássa akkor is ha a cég időközben deaktiválta - pl. módosítás miatt)
        # Active and approved positions by default,
        # OR those for which the student already has an "Accepted" application
        # (so they can see it even if the company has deactivated it in the meantime - e.g. due to modification)
        user = self.request.user
        base_filter = Q(is_active=True, is_approved=True)

        if user.is_authenticated:
            # Koordinátorok és adminok az összes jóváhagyott pozíciót láthatják,
            # akkor is ha inaktívak (pl. beteltek/archiváltak)
            # Coordinators and admins can see all approved positions,
            # even if inactive (e.g. filled/archived)
            if user.user_type.code == "coordinator" or user.is_superuser:
                base_filter = Q(is_approved=True)
            elif hasattr(user, "student_profile"):
                base_filter |= Q(
                    applications__student=user.student_profile,
                    applications__status=Application.StatusChoices.ACCEPTED
                )

        queryset = (
            JobOffer.objects.filter(base_filter)
            .select_related("company", "postal_code", "postal_code__city")
            .annotate(
                accepted_count=Count(
                    "applications",
                    filter=Q(applications__status=Application.StatusChoices.ACCEPTED),
                    distinct=True,
                )
            )
            .distinct()
            .order_by("-created_at")
        )

        # IT képzések azonosítása a hallgató profiljából a matchmaking logikához
        # Identifying IT training courses based on student profiles for matchmaking logic
        if self.request.user.is_authenticated and hasattr(self.request.user, "student_profile"):
            student_program = self.request.user.student_profile.study_program.name.lower()

            # Ellenőrizzük, hogy a hallgató szaka IT-re utal-e
            # Checking if the student's study program refers to IT topics
            is_it_student = any(kw in student_program for kw in IT_PROGRAM_KEYWORDS)

            # Q objektumok dinamikus építése az IT szűréshez a konstansok alapján
            # Dynamic construction of Q objects for IT filtering based on constants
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

            # A hallgató jelentkezésének konkrét státuszának lekérése a gyakorlatra vonatkozóan
            # Checking the specific status of the student's application for the internship

            student_app_query = Application.objects.filter(
                student=self.request.user.student_profile, job_offer_id=OuterRef("pk")
            )
            queryset = queryset.annotate(
                user_application_status=Subquery(student_app_query.values("status")[:1]),
                user_application_closed=Subquery(student_app_query.values("coordinator_approved")[:1]),
            )

        # Keresés kulcsszó alapján (cím vagy leírás)
        # Search by keyword (Title or Description)
        q = self.request.GET.get("q", "").strip()
        if q:
            queryset = queryset.filter(Q(title__icontains=q) | Q(description__icontains=q))

        # Megye / régió alapú szűrés (region paraméter: `region_id`)
        # County/region-based filtering (region parameter: `region_id`)
        region_id = self.request.GET.get("region")
        if region_id:
            queryset = queryset.filter(postal_code__city__region__id=region_id)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["search_query"] = self.request.GET.get("q", "")
        # Elérhető régiók listája a szűrőhöz
        # List of available regions for the filter
        context["regions"] = Region.objects.all().order_by("country__code", "name")
        context["selected_region"] = self.request.GET.get("region")
        # A template könnyebb testreszabása érdekében beküldjük a már leadott jelentkezéseket
        # így a nézeten feltüntethető, hova lőtte el már a jelentkezését
        # To make it easier to customize the template, we send in the applications that have already been submitted
        # so that the view can show where the application has already been sent.
        if self.request.user.is_authenticated and hasattr(self.request.user, "student_profile"):
            current_semester = Semester.objects.filter(is_current=True).first()

            context["max_active_applications"] = settings.MAX_ACTIVE_APPLICATIONS
            context["has_accepted_application"] = self.request.user.student_profile.has_accepted_application
            context["has_active_internship"] = self.request.user.student_profile.has_active_internship
            if current_semester:
                context["active_applications_count"] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    semester=current_semester,
                    status__in=[
                        Application.StatusChoices.PENDING,
                        Application.StatusChoices.CALLED,
                        Application.StatusChoices.RESERVED,
                    ],
                ).count()
            else:
                context["active_applications_count"] = Application.objects.filter(
                    student=self.request.user.student_profile,
                    status__in=[
                        Application.StatusChoices.PENDING,
                        Application.StatusChoices.CALLED,
                        Application.StatusChoices.RESERVED,
                    ],
                ).count()
        else:
            context["active_applications_count"] = 0
            
        context["is_coordinator"] = self.request.user.is_authenticated and (
            self.request.user.user_type.code == "coordinator" or self.request.user.is_superuser
        )
        return context


class StudentJobOfferDetailView(CanBrowseInternshipsMixin, View):
    """
    hu: Egy adott hirdetés részleteit mutatja a diáknak, jelentkezési gombbal.
    en: Shows the student the details of a given advertisement, with an application button.
    """

    def _get_student_context(self, user, job_offer):
        """
        hu: Segédmetódus a hallgató-specifikus adatok (jelentkezés állapota, limitek) lekéréséhez.
        en: Helper method to fetch student-specific data (application status, limits).
        """
        student_data = {
            "application": None,
            "has_applied": False,
            "application_status": None,
            "has_accepted_application": False,
            "has_active_internship": False,
            "active_applications_count": 0,
        }

        if not (user.is_authenticated and user.user_type.code == "student"):
            return student_data

        application = Application.objects.filter(student=user.student_profile, job_offer=job_offer).first()

        student_data["application"] = application
        student_data["has_applied"] = application is not None
        student_data["application_status"] = application.status if application else None

        current_semester = Semester.objects.filter(is_current=True).first()
        active_statuses = [
            Application.StatusChoices.PENDING,
            Application.StatusChoices.CALLED,
            Application.StatusChoices.RESERVED,
        ]

        student_data["has_accepted_application"] = user.student_profile.has_accepted_application
        student_data["has_active_internship"] = user.student_profile.has_active_internship
        if current_semester:
            student_data["active_applications_count"] = Application.objects.filter(
                student=user.student_profile,
                semester=current_semester,
                status__in=active_statuses,
            ).count()
        else:
            student_data["active_applications_count"] = Application.objects.filter(
                student=user.student_profile, status__in=active_statuses
            ).count()

        return student_data

    def _get_eligible_students_for_job(self, job_offer, current_semester):
        """
        hu: Segédmetódus a kiajánlható (szabad és releváns) hallgatók listázásához.
        en: Helper method to list recommendation-eligible (free and relevant) students.
        """
        accepted_apps = Application.objects.filter(
            student=OuterRef("pk"),
            semester=current_semester,
            status=Application.StatusChoices.ACCEPTED,
        )

        # AH: Új: Ne ajánljuk ki azt, aki már kapott meghívót erre a pozícióra
        # AH: New: Don't recommend someone who already received an invitation for this position
        existing_invitations = JobOfferInvitation.objects.filter(
            student=OuterRef("pk"),
            job_offer=job_offer
        )

        is_it_job = any(kw.lower() in job_offer.title.lower() for kw in IT_JOB_KEYWORDS)

        it_program_filter = Q()
        for kw in IT_PROGRAM_KEYWORDS:
            it_program_filter |= Q(study_program__name__icontains=kw)

        students_qs = StudentProfile.objects.annotate(
            has_accepted=Exists(accepted_apps),
            already_invited=Exists(existing_invitations)
        ).filter(has_accepted=False, already_invited=False)

        if is_it_job:
            eligible_students = students_qs.filter(it_program_filter)
        else:
            eligible_students = students_qs.exclude(it_program_filter)

        return eligible_students.select_related("user", "study_program").order_by("user__last_name", "user__first_name")

    def _get_job_offer_queryset(self):
        """
        hu: Segédmetódus a hirdetések szűrt lekérdezéséhez (koordinátorok mindent, diákok csak az engedélyezettet).
        en: Helper method for filtered job offer query (coordinators see everything, students only approved).
        """
        user = self.request.user
        base_filter = Q(is_active=True, is_approved=True)

        # Koordinátor és admin mindent láthat
        # Coordinator and admin can see everything
        if user.is_authenticated and (user.user_type.code == "coordinator" or user.is_superuser):
            return JobOffer.objects.select_related("company", "postal_code", "postal_code__city")

        # Diákoknak a ListView-val megegyező szűrési logika
        # Filtering logic for students identical to ListView
        if user.is_authenticated and hasattr(user, "student_profile"):
            base_filter |= Q(
                applications__student=user.student_profile,
                applications__status=Application.StatusChoices.ACCEPTED
            )

        queryset = JobOffer.objects.select_related(
            "company", "postal_code", "postal_code__city"
        ).filter(base_filter)

        # Matchmaking szűrés diákoknak
        # Matchmaking filtering for students
        if user.is_authenticated and hasattr(user, "student_profile"):
            student_program = user.student_profile.study_program.name.lower()
            is_it_student = any(kw in student_program for kw in IT_PROGRAM_KEYWORDS)

            it_filter = Q()
            for kw in IT_JOB_KEYWORDS:
                it_filter |= Q(title__icontains=kw)

            if is_it_student:
                queryset = queryset.filter(it_filter)
            else:
                queryset = queryset.exclude(it_filter)

        return queryset.distinct()

    def get(self, request, pk):
        queryset = self._get_job_offer_queryset()
        job_offer = get_object_or_404(queryset, pk=pk)

        is_coordinator = request.user.is_authenticated and request.user.user_type.code == "coordinator"
        current_semester = Semester.objects.filter(is_current=True).first()

        # Adatok lekérése segédmetódusokkal
        # Fetching data using helper methods
        student_ctx = self._get_student_context(request.user, job_offer)
        eligible_students = None
        if is_coordinator:
            eligible_students = self._get_eligible_students_for_job(job_offer, current_semester)

        filled_positions = Application.objects.filter(
            job_offer=job_offer, status=Application.StatusChoices.ACCEPTED
        ).count()

        is_full = filled_positions >= job_offer.available_positions

        context = {
            "job": job_offer,
            "current_semester": current_semester,
            "filled_positions": filled_positions,
            "is_full": is_full,
            "is_coordinator": is_coordinator,
            "eligible_students": eligible_students,
            "max_active_applications": settings.MAX_ACTIVE_APPLICATIONS,
            **student_ctx,
        }
        return render(request, "internships/joboffer_detail.html", context)


class RecommendJobView(CoordinatorRequiredMixin, View):
    """
    hu: Koordinátor kiajánlhat egy pozíciót egy diáknak.
    en: Coordinator can recommend a position to a student.
    """

    def post(self, request, pk):
        job_offer = get_object_or_404(JobOffer, pk=pk, is_approved=True)

        if not job_offer.is_active:
            messages.error(request, "Inaktív hirdetéshez nem lehet hallgatót ajánlani.")
            return redirect(JOBOFFER_DETAIL_URL_NAME, pk=pk)
        student_id = request.POST.get("student_id")
        if not student_id:
            messages.warning(request, "Nincs kiválasztva hallgató.")
            return redirect(JOBOFFER_DETAIL_URL_NAME, pk=pk)

        student = get_object_or_404(StudentProfile, pk=student_id)

        # hu: Kiajánlás (Meghívás és Értesítés)
        # en: Job Recommendation (Invitation and Notification)
        JobOfferInvitation.objects.get_or_create(
            job_offer=job_offer,
            student=student,
            defaults={
                "invited_by": request.user,
                "message": (
                    f"A(z) {request.user.get_full_name() or request.user.username} "
                    f"koordinátor javasolja Önnek ezt a pozíciót."
                ),
            },
        )

        # Értesítés a diáknak
        # Notify the student
        create_notification(
            recipient=student.user,
            title="Pozíció kiajánlás",
            message=(
                f"{request.user.get_full_name() or request.user.username} koordinátor kiajánlotta neked "
                f"a(z) {job_offer.company.company_name} - {job_offer.title} pozíciót!"
            ),
            link=reverse(JOBOFFER_DETAIL_URL_NAME, kwargs={"pk": job_offer.pk}),
            category="info",
        )

        # Értesítés a cégnek
        # Notify the company
        create_notification(
            recipient=job_offer.company.user,
            title="Hallgató kiajánlva koordinátor által!",
            message=(
                f"{request.user.get_full_name() or request.user.username} koordinátor kiajánlotta "
                f"{student.user.get_full_name() or student.user.username} hallgatót az Ön "
                f"{job_offer.title} hirdetésére."
            ),
            category="info",
            link=reverse(JOBOFFER_APPLICANTS_URL_NAME, kwargs={"pk": job_offer.pk}),
        )

        messages.success(
            request,
            f"A pozíciót sikeresen kiajánlottad {student.user.get_full_name() or student.user.username} részére!",
        )
        return redirect(JOBOFFER_DETAIL_URL_NAME, pk=job_offer.pk)


class StudentApplicationListView(StudentRequiredMixin, ListView):
    """
    hu: A diák saját magának kilistázhatja a beadott jelentkezéseit.
    en: Students can list their submitted applications themselves.
    """

    model = Application
    template_name = "internships/student_application_list.html"
    context_object_name = "applications"

    def get_queryset(self):
        return (
            Application.objects.filter(student=self.request.user.student_profile)
            .select_related("job_offer", "job_offer__company", "job_offer__postal_code")
            .order_by("-created_at")
        )


# Cég megtekinti a jelentkezőket  # Company reviews applicants


class JobOfferApplicantListView(CompanyRequiredMixin, ListView):
    """
    hu: A cég kilistázza egy adott ajánlat jelentkezőit.
    en: The company lists the applicants for a given offer.
    """

    model = Application
    template_name = "internships/joboffer_applicants.html"
    context_object_name = "applications"

    def dispatch(self, request, *args, **kwargs):
        job_offer = get_object_or_404(
            JobOffer,
            pk=self.kwargs.get("pk"),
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
        job_offer_id = self.kwargs.get("pk")
        job_offer = get_object_or_404(
            JobOffer,
            pk=job_offer_id,
            company=self.request.user.company_profile,
            is_approved=True,
        )

        return (
            Application.objects.filter(job_offer=job_offer)
            .select_related("student", "student__user", "student__study_program")
            .order_by("status", "-created_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        job_offer_id = self.kwargs.get("pk")
        context["job_offer"] = get_object_or_404(
            JobOffer,
            pk=job_offer_id,
            company=self.request.user.company_profile,
            is_approved=True,
        )
        # Egy üres űrlap példányt is átadunk, amivel a POST kérésnél
        # a státuszt lehet váltani modulárisan
        # We also provide an empty form template that can be used to change
        # the status in a modular way in the POST request.
        context["status_form"] = ApplicationStatusUpdateForm()
        return context


class UpdateApplicationStatusView(CompanyRequiredMixin, View):
    """
    hu: A cég frissíti egy hallgató jelentkezésének státuszát, esetleges indoklással.
    en: The company updates the status of a student's application, providing a reason if necessary.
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

        if not form.is_valid():
            error_msg = " ".join([error for errors in form.errors.values() for error in errors])
            messages.error(request, f"Hiba a frissítés során: {error_msg}")
            return redirect(JOBOFFER_APPLICANTS_URL_NAME, pk=pk)

        saved_app = form.save()
        self._handle_accepted_status(saved_app)
        self._send_status_notification(saved_app)

        messages.success(request, "A jelentkezés státusza sikeresen frissítve!")
        return redirect(JOBOFFER_APPLICANTS_URL_NAME, pk=pk)

    def _handle_accepted_status(self, application):
        """
        hu: ACCEPTED státusz esetén visszavonja a diák többi jelentkezését.
        en: In case of ACCEPTED status, it withdraws the student's other applications.
        """
        if application.status == Application.StatusChoices.ACCEPTED:
            # Minden bírálat alatt álló egyéb jelentkezés keresése (globálisan, nem csak féléven belül)
            # Find all other pending applications (globally, not just within a semester)
            other_apps = Application.objects.filter(
                student=application.student,
                status__in=[
                    Application.StatusChoices.PENDING,
                    Application.StatusChoices.CALLED,
                    Application.StatusChoices.RESERVED,
                ],
            ).exclude(pk=application.pk)

            for other_app in other_apps:
                other_app.status = Application.StatusChoices.WITHDRAWN_AUTO
                other_app.rejection_reason = (
                    "A rendszer automatikusan visszavonta, mert a hallgató más pozícióban elfogadásra került."
                )
                other_app.save()

                create_notification(
                    recipient=other_app.student.user,
                    title="Jelentkezés automatikusan visszavonva",
                    message=(
                        f"A(z) '{other_app.job_offer.title}' pozícióra leadott jelentkezésedet a rendszer "
                        f"visszavonta, mert egy másik helyen már elfogadtak."
                    ),
                    category="info",
                    link=reverse(STUDENT_APPLICATION_LIST_URL_NAME),
                )

    def _send_status_notification(self, application):
        """
        hu: Értesítést küld a diáknak a státusz változásáról.
        en: Sends a notification to the student about the status change.
        """
        status_display = application.get_status_display()
        category_map = {
            Application.StatusChoices.ACCEPTED: "success",
            Application.StatusChoices.REJECTED: "danger",
        }
        category = category_map.get(application.status, "info")

        create_notification(
            recipient=application.student.user,
            title=f"Jelentkezés állapota: {status_display}",
            message=(
                f"A(z) '{application.job_offer.title}' pozícióra leadott jelentkezésed "
                f"állapota megváltozott: {status_display}."
            ),
            category=category,
            link=reverse(STUDENT_APPLICATION_LIST_URL_NAME),
        )


# Moderáció (Koordinátorok)  # Moderation (Coordinators)


class CoordinatorDashboardView(CoordinatorRequiredMixin, View):
    """
    HU:
    Koordinátori áttekintő dashboard:
        - Saját cégek és pozíciók
        - Delegált cégek
        - Függőben lévő cégek és pozíciók
        - Összes koordinátor és admin
        - Saját diákok
    EN:
    Coordinator overview dashboard:
        - Own companies and positions
        - Delegated companies
        - Pending companies and positions
        - All coordinators and admins
        - Own students
    """

    def get(self, request):
        semester_list = Semester.objects.all().order_by("-name")

        # Az aktuális félév kiválasztása
        # Selecting the current semester
        semester_id = request.GET.get("semester")
        if semester_id:
            try:
                selected_semester = Semester.objects.get(pk=semester_id)
            except Semester.DoesNotExist:
                selected_semester = semester_list.filter(is_current=True).first() or semester_list.first()
        else:
            selected_semester = semester_list.filter(is_current=True).first() or semester_list.first()

        # 1. Saját kör (saját felelősség)
        # 1. Own scope (own responsibility)
        own_scope_q = Q(job_offers__approved_by=request.user) | Q(
            job_offers__coordinator=request.user
        )
        own_companies_qs = CompanyProfile.objects.filter(own_scope_q).distinct().order_by("company_name")

        # 2. Delegált kör (helyettesítés) - rekurzívan (láncolt delegálás támogatása)
        # 2. Delegated scope (substitution) - recursively (supporting chained delegation)
        delegators = request.user.coordinator_profile.get_recursive_delegators()
        delegator_users = [d.user for d in delegators]

        delegated_scope_q = Q(job_offers__approved_by__in=delegator_users) | Q(
            job_offers__coordinator__in=delegator_users
        )
        delegated_companies_qs = (
            CompanyProfile.objects.filter(delegated_scope_q)
            .distinct()
            .order_by("company_name")
        )

        # Függőben lévő cégek (még nem jóváhagyott cégek)
        # Pending companies (companies not yet approved)
        pending_companies = CompanyProfile.objects.filter(is_approved=False).order_by("-created_at")

        # Függőben lévő pozíciók (még nem jóváhagyott, de aktív pozíciók)
        # Pending positions (unapproved but active job postings)
        pending_job_offers = (
            JobOffer.objects.filter(is_approved=False, is_active=True)
            .select_related("company", "postal_code", "postal_code__city")
            .order_by("-created_at")
        )

        # Függőben lévő hallgatói cégjavaslatok (Onboarding)
        # Pending student company proposals (Onboarding)
        pending_onboardings = CompanyOnboarding.objects.filter(status=CompanyOnboarding.StatusChoices.PENDING).order_by(
            "-created_at"
        )

        def get_dashboard_data(companies_queryset, scope_q):
            data = []
            for company in companies_queryset:
                applications = (
                    Application.objects.filter(scope_q, job_offer__company=company, semester=selected_semester)
                    .select_related("student__user", "job_offer")
                    .order_by("job_offer__title", "-created_at")
                )

                data.append(
                    {
                        "company": company,
                        "applications": applications,
                        "app_count": applications.count(),
                    }
                )
            return data

        # Saját jelentkezések szűrése
        # Own applications filtering
        own_app_scope_q = Q(job_offer__approved_by=request.user) | Q(
            job_offer__coordinator=request.user
        )
        own_dashboard_data = get_dashboard_data(own_companies_qs, own_app_scope_q)

        # Delegált jelentkezések szűrése
        # Delegated applications filtering
        delegated_app_scope_q = Q(job_offer__approved_by__in=delegator_users) | Q(
            job_offer__coordinator__in=delegator_users
        )
        delegated_dashboard_data = get_dashboard_data(delegated_companies_qs, delegated_app_scope_q)

        # Koordinátori kérelmek, ahol én vagyok a `current_reviewer` és függő státuszban van
        # Coordinator requests where I am the `current_reviewer` and the status is pending
        pending_requests = (
            CoordinatorRequest.objects.filter(
                current_reviewer=request.user,
                status=CoordinatorRequest.StatusChoices.PENDING,
            )
            .select_related("job_offer__company", "requester")
            .order_by("-created_at")
        )

        # Összes koordinátor és admin lista
        # List of all coordinators and administrators
        user_model = get_user_model()
        all_coordinators = CoordinatorProfile.objects.select_related("user").order_by("user__username")
        all_admins = user_model.objects.filter(is_staff=True).order_by("username")

        # Delegáló űrlap
        # Delegation form
        delegation_form = CoordinatorDelegationForm(instance=request.user.coordinator_profile)

        # Pozíció átadás űrlap
        # Position transfer form
        my_jobs = (
            JobOffer.objects.filter(approved_by=request.user)
            .select_related("company")
            .order_by("company__company_name", "title")
        )
        transfer_form = JobOfferTransferForm(my_jobs, request.user)
        company_transfer_form = CompanyTransferForm(own_companies_qs, request.user)

        context = {
            "semesters": semester_list,
            "selected_semester": selected_semester,
            "own_dashboard_data": own_dashboard_data,
            "delegated_dashboard_data": delegated_dashboard_data,
            "delegators": delegators,
            "delegation_form": delegation_form,
            "transfer_form": transfer_form,
            "company_transfer_form": company_transfer_form,
            "pending_requests": pending_requests,
            "pending_companies": pending_companies,
            "pending_job_offers": pending_job_offers,
            "pending_onboardings": pending_onboardings,
            "all_coordinators": all_coordinators,
            "all_admins": all_admins,
        }

        return render(request, "internships/coordinator_dashboard.html", context)



class CoordinatorDelegationUpdateView(CoordinatorRequiredMixin, UpdateView):
    """
    hu: Kiválasztott helyettesítők frissítése a koordinátor számára.
    en: Update selected substitutes for the coordinator.
    """

    model = CoordinatorProfile
    form_class = CoordinatorDelegationForm

    def get(self, request, *args, **kwargs):
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)

    def get_object(self, queryset=None):
        return self.request.user.coordinator_profile

    def form_invalid(self, form):
        messages.error(self.request, "Hiba történt a helyettesítők kijelölése során.")
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)

    def form_valid(self, form):
        # Megnézzük kik voltak korábban és kik az újak
        # Let's see who was there before and who is new
        old_delegates = set(self.get_object().delegates.all())
        response = super().form_valid(form)
        new_delegates = set(self.get_object().delegates.all())

        added = new_delegates - old_delegates
        for delegate_profile in added:
            create_notification(
                recipient=delegate_profile.user,
                title="Helyettesítési megbízás",
                message=(
                    f"{self.request.user.get_full_name() or self.request.user.username} "
                    f"koordinátor kijelölt téged helyettesítőnek."
                ),
                category="info",
                link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
            )
        return response

    def get_success_url(self):
        messages.success(self.request, "A helyettesítők listája sikeresen frissítve lett.")
        return reverse(COORDINATOR_DASHBOARD_URL_NAME)


class JobOfferTransferView(CoordinatorRequiredMixin, View):
    """
    HU:
        Egy kiválasztott pozíció koordinátori kezelésének átadása egy másik koordinátornak.
        Ez pozíciószintű átadás: az adott ajánlat `approved_by` mezőjét írjuk át.
    EN:
        Transferring the management of a selected position coordinator to another coordinator.
        This is a position-level transfer: we overwrite the `approved_by` field of the given offer.
    """

    def post(self, request):
        my_jobs = JobOffer.objects.filter(approved_by=request.user)
        form = JobOfferTransferForm(my_jobs, request.user, request.POST)

        if form.is_valid():
            job_offer = form.cleaned_data["job_offer"]
            new_coordinator = form.cleaned_data["new_coordinator"]

            # Frissítjük az ajánlatot amit ez a felhasználó hagyott jóvá
            # We are updating the offer that this user has approved
            job_offer.approved_by = new_coordinator
            job_offer.save()

            # Értesítés az új koordinátornak
            # Notification to new coordinator
            create_notification(
                recipient=new_coordinator,
                title="Pozíció átvéve (Átadás)",
                message=(
                    f"Felügyeleted alá került a(z) '{job_offer.title}' pozíció (Cég: {job_offer.company.company_name})."
                ),
                category="info",
                link=reverse(MODERATION_DETAIL_URL_NAME, kwargs={"pk": job_offer.pk}),
            )

            messages.success(
                request,
                mark_safe(
                    f"A '<strong>{job_offer.title}</strong>' (Cég: <strong>"
                    f"{job_offer.company.company_name}</strong>) pozíció jóváhagyói kezelése "
                    f"sikeresen átadva <strong>{new_coordinator.username}</strong> részére."
                ),
            )
        else:
            messages.error(request, "Hiba a pozíció átadása során. Kérjük próbáld újra.")

        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class CompanyTransferView(CoordinatorRequiredMixin, View):
    """
    HU:
        Teljes cégszintű koordinátori átadás.
        A kiválasztott céghez tartozó, a jelenlegi koordinátorhoz kapcsolódó hirdetéseken
        a jóváhagyói és felelős koordinátori mező átadásra kerül.
    EN:
        Company-wide coordinator transfer.
        In advertisements associated with the selected company and linked to the current coordinator,
        the approver and responsible coordinator fields will be transferred.
    """

    def post(self, request):
        my_companies = CompanyProfile.objects.filter(
            Q(job_offers__approved_by=request.user) | Q(job_offers__coordinator=request.user)
        ).distinct()
        form = CompanyTransferForm(my_companies, request.user, request.POST)

        if not form.is_valid():
            messages.error(request, "Hiba a cég átadása során. Kérjük próbáld újra.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        company = form.cleaned_data["company"]
        new_coordinator = form.cleaned_data["new_coordinator"]

        # Csak az aktuális koordinátor hatáskörébe tartozó hirdetéseken végzünk átadást
        # We only transfer advertisements that fall within the scope of the current coordinator's authority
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

        # Értesítés az új koordinátornak
        # Notification to new coordinator
        create_notification(
            recipient=new_coordinator,
            title="Cég átvéve (Teljes átadás)",
            message=(
                f"A(z) {company.company_name} cég és összesen {transferred_jobs_count} "
                f"pozíciója a te kezelésedbe került."
            ),
            category="warning",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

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
    hu: Koordinátorok listanézete a még jóváhagyásra váró lehetőségekről.
    en: List of coordinators for offers awaiting approval.
    """

    model = JobOffer
    template_name = "internships/joboffer_moderation_list.html"
    context_object_name = "job_offers"
    paginate_by = 15

    def get_queryset(self):
        """
        hu: Csak a jóvá nem hagyott, de aktív (nem elutasított) hirdetéseket kérdezzük le.
        en: Fetch only unapproved but active (not rejected) job offers.
        """
        return (
            JobOffer.objects.filter(is_approved=False, is_active=True)
            .select_related("company", "postal_code", "postal_code__city")
            .order_by("-created_at")
        )


class CoordinatorJobOfferDetailView(CoordinatorRequiredMixin, View):
    """
    hu: Részletes nézet a koordinátorok számára a moderálandó kínálatról.
    en: Detailed view for coordinators about offers to be moderated.
    """

    def get(self, request, pk):
        """
        hu: Részletes adatok lekérése a moderációhoz.
        en: Fetch detailed data for moderation.
        """
        job_offer = get_object_or_404(
            JobOffer.objects.select_related("company", "postal_code", "postal_code__city", "company__user"),
            pk=pk,
        )

        # Cég összes koordinátorának listázása
        # List all coordinators in the company
        company_coordinators = (
            JobOffer.objects.filter(company=job_offer.company, coordinator__isnull=False)
            .select_related("coordinator", "coordinator__coordinator_profile")
            .values_list(
                "coordinator",
                "coordinator__first_name",
                "coordinator__last_name",
                "coordinator__email",
            )
            .distinct()
        )

        # Formázott koordinátor lista
        # Formatted coordinator list
        coordinators_list = [
            {
                "full_name": f"{first_name} {last_name}".strip() or email.split("@")[0],
                "email": email,
            }
            for _, first_name, last_name, email in company_coordinators
        ]

        # Foglalt helyek számítása
        # Calculation of reserved seats
        filled_positions = Application.objects.filter(
            job_offer=job_offer, status=Application.StatusChoices.ACCEPTED
        ).count()

        return render(
            request,
            "internships/joboffer_moderation_detail.html",
            {
                "job": job_offer,
                "company_coordinators": coordinators_list,
                "filled_positions": filled_positions,
            },
        )


class JobOfferApproveView(CoordinatorRequiredMixin, View):
    """
    hu: Kiválasztott pozíció jóváhagyása vagy elutasítása.
    en: Approval or rejection of selected position.
    """

    def post(self, request, pk):
        """
        hu: Jóváhagyási akció feldolgozása POST kérés alapján.
        en: Process approval action based on POST request.
        """
        job_offer = get_object_or_404(JobOffer, pk=pk)
        action = request.POST.get("action")

        if action == "approve":
            if job_offer.is_approved:
                messages.warning(request, f"A(z) '{job_offer.title}' hirdetés már jóvá van hagyva.")
                return redirect(JOB_OFFER_MODERATION_REDIRECT_URL)

            job_offer.is_approved = True
            job_offer.approved_by = request.user
            job_offer.approved_at = timezone.now()
            job_offer.save()

            # Értesítés a cégnek
            # Notification to company
            create_notification(
                recipient=job_offer.company.user,
                title="Hirdetés jóváhagyva",
                message=(
                    f"A(z) '{job_offer.title}' hirdetésedet a koordinátor jóváhagyta, "
                    f"mostantól jelentkezhetnek rá a hallgatók."
                ),
                category="success",
                link=reverse(JOBOFFER_LIST_URL_NAME),
            )

            messages.success(request, f"A(z) '{job_offer.title}' hirdetés sikeresen jóváhagyva.")
        elif action == "reject":
            job_offer.is_active = False
            job_offer.save()

            # Értesítés a cégnek
            # Notification to company
            create_notification(
                recipient=job_offer.company.user,
                title="Hirdetés elutasítva",
                message=f"A(z) '{job_offer.title}' hirdetésed elutasításra került a koordinátor által.",
                category="danger",
                link=reverse(JOBOFFER_LIST_URL_NAME),
            )

            messages.success(request, f"A(z) '{job_offer.title}' hirdetés elutasítva.")

        return redirect(JOB_OFFER_MODERATION_REDIRECT_URL)


# GYAKORLATI MUNKANAPLÓ  # PRACTICAL WORK DIARY
class InternshipLogListView(StudentRequiredMixin, ListView):
    """
    HU:
        Diák: Saját naplóbejegyzéseinek listázása egy adott jelentkezéshez (ami ACCEPTED).
        Az aktuális óraszámot is kiszámolja a sablon számára.
    EN:
        Student: Listing your own diary entries for a specific application (which is ACCEPTED).
        It also calculates the current number of hours for the template.
    """

    model = InternshipLog
    template_name = "internships/internship_log_student.html"
    context_object_name = "logs"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application,
            pk=self.kwargs["application_id"],
            student=self.request.user.student_profile,
            status=Application.StatusChoices.ACCEPTED,
        )
        return InternshipLog.objects.filter(application=self.application).order_by("-date", "-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["application"] = self.application

        # Összes ledolgozott óra számítása
        # Calculation of total hours worked
        total_hours = sum(log.hours_worked for log in context["logs"])
        context["total_hours"] = total_hours

        # A kötelező óraszámot a hallgató képzési szintje határozza meg
        # The number of compulsory hours is determined by the student's level of education
        context["required_hours"] = self.application.student.required_internship_hours

        return context


class InternshipLogCreateView(StudentRequiredMixin, CreateView):
    """
    hu: Diák: Új napló bejegyzés rögzítése.
    en: Student: Recording a new diary entry.
    """

    model = InternshipLog
    form_class = InternshipLogForm
    template_name = "internships/internship_log_student_form.html"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def dispatch(self, request, *args, **kwargs):
        self.application = get_object_or_404(
            Application,
            pk=self.kwargs["application_id"],
            student=self.request.user.student_profile,
            status=Application.StatusChoices.ACCEPTED,
        )
        if self.application.coordinator_approved:
            messages.error(request, "Ez a szakmai gyakorlat már le van zárva, új bejegyzés nem rögzíthető.")
            return redirect(
                STUDENT_INTERNSHIP_LOGS_URL_NAME,
                application_id=self.application.pk,
            )
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if not hasattr(kwargs.get("instance"), "application") or kwargs["instance"].application is None:
            if "instance" not in kwargs or kwargs["instance"] is None:
                kwargs["instance"] = self.model()
            kwargs["instance"].application = self.application
        return kwargs

    def form_valid(self, form):
        form.instance.application = self.application
        messages.success(self.request, "A naplóbejegyzés sikeresen rögzítve.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            STUDENT_INTERNSHIP_LOGS_URL_NAME,
            kwargs={"application_id": self.application.pk},
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["application"] = self.application
        return context


class InternshipLogUpdateView(StudentRequiredMixin, UpdateView):
    """
    hu: Diák: Meglévő, MÉG NEM HITELESÍTETT napló bejegyzés módosítása.
    en: Student: Modification of an existing, NOT YET VERIFIED diary (log) entry.
    """

    model = InternshipLog
    form_class = InternshipLogForm
    template_name = "internships/internship_log_student_form.html"

    def get_queryset(self):
        """
        hu: Csak a saját és még alá nem írt bejegyzéseket szerkesztheti.
        en: Can only edit own posts (diary notes) and posts (diary notes) that have not yet been signed.
        """
        return InternshipLog.objects.filter(
            application__student=self.request.user.student_profile,
            application__coordinator_approved=False,
            employer_signed=False,
            student_signed=False,
        )

    def form_valid(self, form):
        messages.success(self.request, "A naplóbejegyzés sikeresen módosítva.")
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            STUDENT_INTERNSHIP_LOGS_URL_NAME,
            kwargs={"application_id": self.object.application.pk},
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["application"] = self.object.application
        return context


class SignatureGenerateVerifyView(LoginRequiredMixin, View):
    """
    HU:
        API végpont a 6 jegyű hitelesítési kód generálásához és ellenőrzéséhez.
        Mind a diák, mind a mentor ezt használja az 'InternshipLog' véglegesítéséhez.
    EN:
        API endpoint for generating and verifying the 6-digit authentication code.
        Both the student and mentor use this to finalize the 'InternshipLog'.
    """

    def _get_lockout_keys(self, request, log_id):
        base = f"signature_auth_{request.user.id}_{log_id}"
        return f"{base}_attempts", f"{base}_lockout"

    def _get_lockout_seconds_left(self, request, log_id):
        _, lockout_key = self._get_lockout_keys(request, log_id)
        unlock_at = cache.get(lockout_key)
        if not unlock_at:
            return 0
        return max(1, int(unlock_at - timezone.now().timestamp()))

    def _send_notifications(self, request, log, is_student, is_employer):
        """
        hu: Értesítések küldése a feleknek és a koordinátornak.
        en: Sending notifications to parties and the coordinator.
        """
        user_name = request.user.get_full_name() or request.user.username
        job_offer = log.application.job_offer

        # Koordinátor(ok) meghatározása
        # Determine coordinator(s)
        coordinators = set()

        # 1. Kijelölt felelős koordinátor
        if job_offer.coordinator:
            coordinators.add(job_offer.coordinator)

        # 2. Aki jóváhagyta a hirdetést
        if job_offer.approved_by:
            coordinators.add(job_offer.approved_by)

        # 3. Aki jóváhagyta a céget (fallback, ha nincs konkrét gazdája a hirdetésnek)
        if not coordinators and job_offer.company.approved_by:
            coordinators.add(job_offer.company.approved_by)

        if is_student:
            # Értesítés a munkáltatónak
            # Notification to employer
            create_notification(
                recipient=job_offer.company.user,
                title="Napló hitelesítve (Hallgató)",
                message=(
                    f"{user_name} hallgató hitelesítette a(z) {log.date} napi naplóbejegyzését. Kérjük, írd alá te is!"
                ),
                category="info",
                link=reverse(
                    EMPLOYER_INTERNSHIP_LOGS_URL_NAME,
                    kwargs={"application_id": log.application.id},
                ),
            )
            # Értesítés a koordinátornak / koordinátoroknak
            # Notification to coordinator(s)
            for coord in coordinators:
                create_notification(
                    recipient=coord,
                    title="Napló aláírva (Hallgató)",
                    message=(
                        f"{log.application.student.user.get_full_name() or log.application.student.user.username} "
                        f"hallgató aláírt egy naplóbejegyzést ({log.date})."
                    ),
                    category="info",
                    link=reverse(
                        COORDINATOR_INTERNSHIP_LOGS_URL_NAME,
                        kwargs={"application_id": log.application.id},
                    ),
                )
        elif is_employer:
            # Értesítés a hallgatónak
            # Notification to student
            create_notification(
                recipient=log.application.student.user,
                title="Napló hitelesítve (Munkáltató)",
                message=f"A munkáltató hitelesítette a {log.date} napi naplóbejegyzésedet!",
                category="success",
                link=reverse(
                    STUDENT_INTERNSHIP_LOGS_URL_NAME,
                    kwargs={"application_id": log.application.id},
                ),
            )
            # Értesítés a koordinátornak / koordinátoroknak
            # Notification to coordinator(s)
            for coord in coordinators:
                create_notification(
                    recipient=coord,
                    title="Napló aláírva (Munkáltató)",
                    message=(
                        f"A munkáltató aláírt egy naplóbejegyzést ({log.date}) "
                        f"{log.application.student.user.get_full_name() or log.application.student.user.username} "
                        f"hallgatóhoz."
                    ),
                    category="info",
                    link=reverse(
                        COORDINATOR_INTERNSHIP_LOGS_URL_NAME,
                        kwargs={"application_id": log.application.id},
                    ),
                )

    def _validate_auth_code(
        self,
        request,
        log_id,
        submitted_code,
        attempts_key,
        lockout_key,
        max_attempts,
        lockout_seconds,
    ):
        """
        hu: Kód ellenőrzése és brute-force elleni védelem kezelése.
        en: Code verification and brute-force protection handling.
        """
        session_data = request.session.get(f"auth_code_{log_id}")

        if not session_data:
            return False, JsonResponse({"success": False, "message": "Nem található érvényes kód. Kérj újat!"})

        # Lejárt-e az idő?
        # Is the time up?
        if timezone.now().timestamp() > session_data["expire_at"]:
            del request.session[f"auth_code_{log_id}"]
            return False, JsonResponse(
                {
                    "success": False,
                    "message": "A kód érvényessége lejárt (20 másodperc).",
                }
            )

        if session_data["code"] != submitted_code:
            attempts = cache.get(attempts_key, 0) + 1
            if attempts >= max_attempts:
                unlock_at = timezone.now().timestamp() + lockout_seconds
                cache.set(lockout_key, unlock_at, lockout_seconds)
                cache.delete(attempts_key)
                return False, JsonResponse(
                    {
                        "success": False,
                        "message": "Túl sok hibás kód. A hitelesítés ideiglenesen zárolva lett.",
                        "locked": True,
                        "retry_after": lockout_seconds,
                    },
                    status=429,
                )

            cache.set(attempts_key, attempts, lockout_seconds)
            return False, JsonResponse(
                {
                    "success": False,
                    "message": f"Hibás biztonsági kód! Még {max_attempts - attempts} próbálkozásod maradt.",
                    "locked": False,
                    "attempts_left": max_attempts - attempts,
                }
            )

        return True, None

    def get(self, request, log_id):
        # 1. Kód generálása (megnyitotta a modalt)
        # 1. Generate code (opened the modal)
        log = get_object_or_404(InternshipLog, id=log_id)

        # Jogosultság ellenőrzése
        # Authorization check
        is_student = (
            hasattr(request.user, "student_profile") and log.application.student == request.user.student_profile
        )
        is_employer = (
            hasattr(request.user, "company_profile")
            and log.application.job_offer.company == request.user.company_profile
        )

        if not (is_student or is_employer):
            return JsonResponse({"error": "Nincs jogosultságod ehhez a bejegyzéshez."}, status=403)

        if log.application.coordinator_approved:
            return JsonResponse({"error": "Ez a szakmai gyakorlat már le van zárva."}, status=403)

        # Brute-force kizárás esetén új kód sem kérhető
        # In the event of a brute-force lockout, a new code cannot be requested.
        retry_after = self._get_lockout_seconds_left(request, log_id)
        if retry_after > 0:
            return JsonResponse(
                {
                    "error": "Túl sok hibás hitelesítési próbálkozás.",
                    "locked": True,
                    "retry_after": retry_after,
                },
                status=429,
            )

        # Generálunk egy 6 jegyű kódot
        # We generate a 6-digit code
        auth_code = str(random.randint(100000, 999999))

        # Eltároljuk a session-ben a kódhoz tartozó log ID-t és a lejárati időt
        # (20 másodperc = kb. 25-öt hagyunk hálózati késéssel)
        # We store the log ID associated with the code and the expiration time
        # (20 seconds = approx. 25 seconds for network delay) in the session
        expire_at = timezone.now() + timezone.timedelta(seconds=25)

        request.session[f"auth_code_{log_id}"] = {
            "code": auth_code,
            "expire_at": expire_at.timestamp(),
        }

        return JsonResponse({"code": auth_code})

    def post(self, request, log_id):
        # 2. Kód ellenőrzése és lementése (rányomott a hitelesítésre)
        # 2. Verify and save the code (pressed for authentication)
        log = get_object_or_404(InternshipLog, id=log_id)
        submitted_code = request.POST.get("code")

        is_student = (
            hasattr(request.user, "student_profile") and log.application.student == request.user.student_profile
        )
        is_employer = (
            hasattr(request.user, "company_profile")
            and log.application.job_offer.company == request.user.company_profile
        )

        if not (is_student or is_employer):
            return JsonResponse(
                {
                    "success": False,
                    "message": "Nincs jogosultságod ehhez a bejegyzéshez.",
                },
                status=403,
            )

        if log.application.coordinator_approved:
            return JsonResponse(
                {
                    "success": False,
                    "message": "Ez a szakmai gyakorlat már le van zárva.",
                },
                status=403,
            )

        max_attempts = getattr(settings, "SIGNATURE_MAX_ATTEMPTS", 5)
        lockout_seconds = getattr(settings, "SIGNATURE_LOCKOUT_SECONDS", 300)
        attempts_key, lockout_key = self._get_lockout_keys(request, log_id)

        retry_after = self._get_lockout_seconds_left(request, log_id)
        if retry_after > 0:
            return JsonResponse(
                {
                    "success": False,
                    "message": "Túl sok hibás hitelesítési próbálkozás. Próbáld újra később.",
                    "locked": True,
                    "retry_after": retry_after,
                },
                status=429,
            )

        # Kód ellenőrzése
        # Code verification
        is_valid, error_response = self._validate_auth_code(
            request,
            log_id,
            submitted_code,
            attempts_key,
            lockout_key,
            max_attempts,
            lockout_seconds,
        )
        if not is_valid:
            return error_response

        # Ha minden jó, rögzítjük az aláírást
        # If everything is OK, we will record the signature.
        if is_student:
            log.student_signed = True
            log.student_signed_at = timezone.now()
        elif is_employer:
            log.employer_signed = True
            log.employer_signed_at = timezone.now()

        log.save()

        # Értesítések küldése
        # Send notifications
        self._send_notifications(request, log, is_student, is_employer)

        cache.delete(attempts_key)
        cache.delete(lockout_key)

        # Töröljük a munkamenetből a biztonság kedvéért
        # Delete from session for security reasons
        del request.session[f"auth_code_{log_id}"]

        return JsonResponse({"success": True, "message": "Sikeres hitelesítés!"})


class EmployerInternshipLogListView(CompanyRequiredMixin, ListView):
    """
    hu: Munkáltató: Egy kiválasztott diák (Application) gyakorlati naplójának megtekintése és jóváhagyása.
    en: Employer: Review and approve the practical training log of a selected student (Application).
    """

    model = InternshipLog
    template_name = "internships/internship_log_employer.html"
    context_object_name = "logs"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application.objects.select_related("student__user", "student__study_program", "job_offer"),
            pk=self.kwargs["application_id"],
            job_offer__company=self.request.user.company_profile,
            status=Application.StatusChoices.ACCEPTED,
        )
        return InternshipLog.objects.filter(application=self.application).order_by("-date", "-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["application"] = self.application

        # Összesített óraszám kiszámítása a cégnek is
        # Calculation of total hours for the company as well
        total_hours = sum(log.hours_worked for log in context["logs"])
        context["total_hours"] = total_hours

        context["required_hours"] = self.application.student.required_internship_hours

        return context


class CoordinatorInternshipLogListView(CoordinatorRequiredMixin, ListView):
    """
    hu: Koordinátor: Egy kiválasztott diák (Application) gyakorlati naplójának megtekintése (csak olvasható).
    en: Coordinator: Viewing the practical diary of a selected student (Application) (read-only).
    """

    model = InternshipLog
    template_name = "internships/internship_log_coordinator.html"
    context_object_name = "logs"

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.application = None

    def get_queryset(self):
        self.application = get_object_or_404(
            Application.objects.select_related(
                "student__user", "student__study_program", "job_offer__company", "coordinator_approved_by"
            ),
            pk=self.kwargs["application_id"],
            status=Application.StatusChoices.ACCEPTED,
        )

        # Jogosultság ellenőrzése a rekurzív delegálást is támogató helperrel
        # Authorization check with helper that also supports recursive delegation
        if not is_coordinator_authorized_for_application(self.request.user, self.application):
            raise PermissionDenied("Nincs jogosultságod ennek a gyakorlati naplónak a megtekintéséhez.")

        return InternshipLog.objects.filter(application=self.application).order_by("-date", "-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["application"] = self.application

        total_hours = sum(log.hours_worked for log in context["logs"])
        context["total_hours"] = total_hours

        context["required_hours"] = self.application.student.required_internship_hours

        # A template számára is átadjuk, hogy lezárhatja-e (bár a View is védi)
        # We also pass it to the template if they can close it (although the View also protects it)
        context["can_finalize"] = not self.application.coordinator_approved

        return context


class CoordinatorInternshipLogFinalizeView(CoordinatorRequiredMixin, View):
    """
    hu: Koordinátor hitelesíti és lezárja a hallgató gyakorlatát, megjegyzést is fűzve hozzá.
    en: The coordinator validates and closes the student's internship, adding comments.
    """

    def post(self, request, application_id):
        application = get_object_or_404(Application, pk=application_id, status=Application.StatusChoices.ACCEPTED)

        # Jogosultság ellenőrzése a rekurzív delegálást is támogató helperrel
        # Authorization check with helper that also supports recursive delegation
        if not is_coordinator_authorized_for_application(request.user, application):
            messages.error(
                request,
                "Nincs jogosultságod a gyakorlat lezárására (nem te vagy a felelős "
                "koordinátor/jóváhagyó, illetve nem vagy a delegáltja).",
            )
            return redirect(COORDINATOR_INTERNSHIP_LOGS_URL_NAME, application_id=application_id)

        comment = request.POST.get("coordinator_comment", "")
        closure_reason = request.POST.get("closure_reason", "")

        application.closure_reason = closure_reason
        application.coordinator_approved = True
        application.coordinator_approved_at = timezone.now()
        application.coordinator_approved_by = request.user
        application.coordinator_comment = comment
        application.save()

        # Értesítés a hallgatónak
        # Notification to student
        create_notification(
            recipient=application.student.user,
            title="Gyakorlat lezárva",
            message=(
                f"A(z) '{application.job_offer.title}' pozíción végzett szakmai "
                f"gyakorlatodat a koordinátor lezárta és hitelesítette."
            ),
            category="success",
            link=reverse(
                STUDENT_INTERNSHIP_LOGS_URL_NAME,
                kwargs={"application_id": application.id},
            ),
        )

        # Értesítés a cégnek
        # Notification to company
        create_notification(
            recipient=application.job_offer.company.user,
            title="Gyakorlat lezárva",
            message=(
                f"A(z) '{application.job_offer.title}' pozícióhoz kapcsolódó szakmai gyakorlatot a koordinátor lezárta."
            ),
            category="info",
            link=reverse(
                EMPLOYER_INTERNSHIP_LOGS_URL_NAME,
                kwargs={"application_id": application.id},
            ),
        )

        # Értesítjük a hallgatót és a cég kapcsolattartóját e-mailben (ha van beállítva cím)
        # We will notify the student and the company contact person by email (if an address has been set up)
        student_email = getattr(application.student.user, "email", None)
        employer_user = getattr(application.job_offer.company, "user", None)
        employer_email = getattr(employer_user, "email", None) if employer_user else None

        subject = f"Gyakorlat lezárva: {application.job_offer.title}"
        student_notification = (
            f"Tisztelt {application.student.user.first_name},\n\n"
            f"A(z) '{application.job_offer.title}' gyakorlati jelentkezésedet a koordinátor véglegesítette.\n"
            f"Megjegyzés: {comment}\n\n"
            "Köszönjük,\nEdu_Jobs csapata"
        )

        employer_notification = (
            f"Tisztelt {application.job_offer.company.company_name},\n\n"
            f"A(z) '{application.job_offer.title}' pozícióhoz kapcsolódó gyakorlati "
            f"napló véglegesítésre került a koordinátor által.\n"
            f"Hallgató: {application.student.user.get_full_name()} ({application.student.user.username})\n"
            f"Megjegyzés: {comment}\n\n"
            "Köszönjük,\nEdu_Jobs csapata"
        )

        # Nem küldünk tényleges e-mailt a fejlesztői/próba környezetben.
        # Helyette naplózzuk, hogy milyen értesítések történnének (szimulált).
        # We do not send actual emails in the developer/test environment.
        # Instead, we log what notifications would be sent (simulated).
        logger = logging.getLogger(__name__)
        if student_email:
            logger.info("Simulated notification to student %s: %s", student_email, subject)
            logger.debug("Student notification content: %s", student_notification)
        if employer_email:
            logger.info("Simulated notification to employer %s: %s", employer_email, subject)
            logger.debug("Employer notification content: %s", employer_notification)

        messages.success(request, "A szakmai gyakorlati napló sikeresen lezárva és hitelesítve lett!")
        return redirect(COORDINATOR_INTERNSHIP_LOGS_URL_NAME, application_id=application_id)


class InternshipLogPDFPrintView(LoginRequiredMixin, View):
    """
    HU:
        "PDF generáló" / Nyomtatható nézet a szakmai gyakorlati naplóhoz.
        CSS Media Print segítségével tiszta A4-es dokumentum formázással.
        Biztonsági validációt végez: ellenőrzi a session aktívitását és a felhasználó jogosultságait.
    EN:
        "PDF generator" / Printable view for the professional practice log.
        With CSS Media Print, you get clean A4 document formatting.
        Performs security validation: checks session activity and user permissions.
    """

    def get(self, request, application_id):
        # Explicit munkamenet ellenőrzés: ha lejárt, hitelesítés nélkül nem nyomtathat
        # Explicit session check: if expired, cannot print without authentication
        if not request.user.is_authenticated:
            return HttpResponseForbidden("Hitelesítésed lejárt! Kérjük, jelentkezz be újra a nyomtatáshoz.")

        application = get_object_or_404(
            Application.objects.select_related(
                "student__user",
                "student__study_program",
                "job_offer__company",
                "job_offer__company__user",
                "coordinator_approved_by",
                "coordinator_approved_by__coordinator_profile",
            ),
            pk=application_id,
            status=Application.StatusChoices.ACCEPTED,
        )

        # Jogosultság ellenőrzése
        # Authorization check
        is_student = hasattr(request.user, "student_profile") and application.student == request.user.student_profile
        is_employer = (
            hasattr(request.user, "company_profile") and application.job_offer.company == request.user.company_profile
        )
        is_coordinator = hasattr(request.user, "coordinator_profile")

        if not (is_student or is_employer or is_coordinator):
            return HttpResponseForbidden("Nincs jogosultságod ehhez a dokumentumhoz.")

        # Üzleti szabály: A nyomtatható napló csak a koordinátori lezárás után érhető el a hallgató/munkáltató számára
        # Business rule: The printable log is only available to the student/employer after coordinator closure
        if not application.coordinator_approved and not is_coordinator:
            return HttpResponseForbidden("A szakmai gyakorlati napló csak a koordinátori lezárás után nyomtatható.")

        if is_student:
            return_to_url = reverse(
                STUDENT_INTERNSHIP_LOGS_URL_NAME,
                kwargs={"application_id": application.id},
            )
        elif is_employer:
            return_to_url = reverse(
                EMPLOYER_INTERNSHIP_LOGS_URL_NAME,
                kwargs={"application_id": application.id},
            )
        else:
            return_to_url = reverse(
                COORDINATOR_INTERNSHIP_LOGS_URL_NAME,
                kwargs={"application_id": application.id},
            )

        logs = InternshipLog.objects.filter(application=application).order_by("date")
        total_hours = sum(log.hours_worked for log in logs)
        has_logs = logs.exists()

        # Aláírási állapotok ellenőrzése a sablonhoz
        # Checking signature status for the template
        # Ha nincs napló, akkor is tekinthetjük "aláírtnak" minden (nulla) bejegyzést
        all_student_signed = not logs.filter(student_signed=False).exists()
        all_employer_signed = not logs.filter(employer_signed=False).exists()

        # PDF fájlnév/file name: neptun__Edu_Jobs__datetime.pdf
        neptun_code = application.student.user.username.upper()
        pdf_timestamp = timezone.now().strftime("%Y%m%d_%H%M%S")
        pdf_filename = f"{neptun_code}__Edu_Jobs__{pdf_timestamp}.pdf"

        context = {
            "application": application,
            "logs": logs,
            "has_logs": has_logs,
            "all_student_signed": all_student_signed,
            "all_employer_signed": all_employer_signed,
            "total_hours": total_hours,
            "required_hours": application.student.required_internship_hours,
            "current_date": timezone.now(),
            "return_to_log_url": return_to_url,
            "is_pdf_export": False,
        }

        # Ha nem PDF exportot kért, hanem csak a sima előnézetet a böngészőben
        # If no PDF export requested, just the browser preview
        if request.GET.get("export") != "pdf":
            return render(request, "internships/internship_log_print.html", context)

        # PDF GENERÁLÁS: Itt már True-ra állítjuk az export jelzőt
        # PDF GENERATION: Set the export flag to True
        context["is_pdf_export"] = True
        html_string = render(request, "internships/internship_log_print.html", context).content.decode("utf-8")

        # 2. Védelem beállítása: A tulajdonosi jelszó a hallgató Neptun kódja (kisbetűs!!)
        # 2. Protection: The owner password is the student's Neptun code (lowercase!!)
        password = neptun_code.lower()

        # 3. Metaadatok (Vízjel helyett metaadat védelem)
        # 3. Metadata (Metadata protection instead of watermark)
        uuid_key = getattr(application, "uuid_key", str(application.id))

        metadata = {
            "/Title": f"Szakmai gyakorlat napló - {application.student.user.get_full_name()}",
            "/Author": "Edu_Jobs (Antigravity)",
            "/Subject": f"Szakmai gyakorlat igazolás - {uuid_key}",
            "/Creator": "Edu_Jobs Internship Management System",
            "/Producer": "WeasyPrint + pypdf",
        }

        pdf_file = generate_protected_pdf(html_string, password=password, metadata=metadata)

        response = FileResponse(pdf_file, content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="{pdf_filename}"'
        return response


# Koordinátori kérelmek kezelése  # Handling coordinator requests


class VolunteerAsCoordinatorView(CoordinatorRequiredMixin, View):
    """
    HU:
        Koordinátor vállalhatja egy JobOffer koordinálását.
        Létrejön egy függő állapotú CoordinatorRequest, amely értesítésre vár.
    EN:
        A coordinator can take on the coordination of a JobOffer.
        A CoordinatorRequest with pending status is created, awaiting notification.
    """

    def post(self, request, pk):
        job_offer = get_object_or_404(JobOffer, pk=pk)

        # Ellenőrzés: van-e már koordinátora?
        # Check: Does it already have a coordinator?
        if job_offer.coordinator:
            messages.error(request, "Ennek a pozíciónak már van koordinátora.")
            return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)

        # Ellenőrzés: van-e már függő kérelme ennek a koordinátornak?
        # Check: Does this coordinator already have a pending request?
        existing_request = CoordinatorRequest.objects.filter(
            job_offer=job_offer,
            requester=request.user,
            status=CoordinatorRequest.StatusChoices.PENDING,
        ).exists()

        if existing_request:
            messages.warning(request, "Már létezik függőben lévő kérelmed erre a pozícióra.")
            return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)

        # Létrehozzuk a kérelmet
        # We create the application
        CoordinatorRequest.objects.create(
            job_offer=job_offer,
            requester=request.user,
            current_reviewer=request.user,  # Kezdetben saját magát értesíti, de ez lehet más is
            # Initially, it notifies itself, but it could be someone else
            status=CoordinatorRequest.StatusChoices.PENDING,
        )

        messages.success(
            request,
            "Kérelmedet sikeresen elküldted. Az értesítést láthatod a dashboardon.",
        )

        # Értesítés saját magának (visszaigazolás)
        # Notification to self (confirmation)
        create_notification(
            recipient=request.user,
            title="Vállalási kérelem regisztrálva",
            message=f"Vállalási kérelmed rögzítve lett a(z) '{job_offer.title}' pozícióra. Elbírálás után értesítünk.",
            category="info",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

        return redirect(EMPLOYER_PROFILE_DETAIL_URL_NAME, pk=job_offer.company.pk)


class AcceptCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    HU:
        A koordinátor elfogadja a saját kérelmét vagy egy továbbított kérelmet.
        A job_offer.coordinator mező beállításra kerül, a kérelem státusza ACCEPTED lesz.
        Minden egyéb pending kérelem erre a pozícióra automatikusan WITHDRAWN-né válik ("elkelt").
    EN:
        The coordinator accepts their own application or a forwarded application.
        The job_offer.coordinator field is set, and the application status becomes ACCEPTED.
        All other pending applications for this position automatically become WITHDRAWN ("filled").
    """

    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a `current_reviewer` fogadhatja el
        # Review: only `current_reviewer` can accept
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod elfogadni ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem függő állapotban van-e?
        # Check: Is the request pending?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Elfogadás: beállítjuk a koordinátort
        # Acceptance: we set the coordinator
        job_offer = coord_request.job_offer
        job_offer.coordinator = coord_request.requester
        job_offer.save()

        # Státusz frissítése
        # Status update
        coord_request.status = CoordinatorRequest.StatusChoices.ACCEPTED
        coord_request.resolved_at = timezone.now()
        coord_request.save()

        # Értesítés a beküldőnek
        # Notification to requester
        create_notification(
            recipient=coord_request.requester,
            title="Koordinátori kérelem elfogadva",
            message=(
                f"A(z) '{coord_request.job_offer.title}' pozícióra vonatkozó "
                f"koordinátori vállalásodat a rendszer elfogadta."
            ),
            category="success",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

        messages.success(
            request,
            f"Sikeresen vállaltad a(z) {job_offer.title} pozíció koordinálását.",
        )
        # Minden egyéb pending kérelem erre a pozícióra "elkelt" státuszt kap
        # All other pending applications for this position will be given "filled" status
        CoordinatorRequest.objects.filter(job_offer=job_offer, status=CoordinatorRequest.StatusChoices.PENDING).exclude(
            pk=coord_request.pk
        ).update(
            status=CoordinatorRequest.StatusChoices.WITHDRAWN,
            resolved_at=timezone.now(),
        )

        messages.success(
            request,
            (
                f"Sikeresen elfogadtad a kérelmet! "
                f"{coord_request.requester.get_full_name() or coord_request.requester.username} "
                f"lett a pozíció koordinátora."
            ),
        )
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class RejectCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    hu: A koordinátor elutasítja a kérelmet indoklással.
    en: The coordinator rejects the request with justification.
    """

    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a `current_reviewer` utasíthatja el
        # Review: only `current_reviewer` can reject
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod elutasítani ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem függő állapotban van-e?
        # Check: Is the request pending?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Indoklás kötelező
        # Justification required
        rejection_reason = request.POST.get("rejection_reason", "").strip()
        if not rejection_reason:
            messages.error(request, "Az elutasításhoz kötelező indoklást megadni.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Elutasítás
        # Rejection
        coord_request.status = CoordinatorRequest.StatusChoices.REJECTED
        coord_request.rejection_reason = rejection_reason
        coord_request.resolved_at = timezone.now()
        coord_request.save()

        # Értesítés a beküldőnek
        # Notification to requester
        create_notification(
            recipient=coord_request.requester,
            title="Koordinátori kérelem elutasítva",
            message=(
                f"A(z) '{coord_request.job_offer.title}' pozícióra vonatkozó koordinátori "
                f"vállalásodat elutasították. Indoklás: {rejection_reason}"
            ),
            category="danger",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

        messages.success(request, "Kérelmet sikeresen elutasítottad.")
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class ForwardCoordinatorRequestView(CoordinatorRequiredMixin, View):
    """
    HU:
        A koordinátor továbbítja a kérelmet egy másik koordinátornak.
        A current_reviewer mező frissítésre kerül, a státusz FORWARDED lesz egy pillanatra,
        majd újra PENDING, hogy az új reviewer dönthessen róla.
    EN:
        The coordinator forwards the request to another coordinator.
        The current_reviewer field is updated, the status becomes FORWARDED for a moment,
        then PENDING again so that the new reviewer can decide on it.
    """

    def post(self, request, pk):
        coord_request = get_object_or_404(CoordinatorRequest, pk=pk)

        # Ellenőrzés: csak a `current_reviewer` továbbíthatja
        # Review: only `current_reviewer` can forward
        if coord_request.current_reviewer != request.user:
            messages.error(request, "Nincs jogosultságod továbbítani ezt a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Ellenőrzés: a kérelem függő állapotban van-e?
        # Check: Is the request pending?
        if coord_request.status != CoordinatorRequest.StatusChoices.PENDING:
            messages.error(request, COORDINATOR_REQUEST_NOT_PROCESSABLE_MSG)
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Új reviewer kiválasztása (user_id)
        # Selecting a new reviewer (user_id)
        new_reviewer_id = request.POST.get("new_reviewer")
        forward_reason = request.POST.get("forward_reason", "").strip()

        if not new_reviewer_id:
            messages.error(request, "Válassz ki egy koordinátort, akinek továbbítod a kérelmet.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        user_model = get_user_model()
        try:
            new_reviewer = user_model.objects.get(pk=new_reviewer_id)

            # Ellenőrzés: az új reviewer koordinátor-e?
            # Check: Is the new reviewer a coordinator?
            if not hasattr(new_reviewer, "coordinator_profile"):
                messages.error(request, "A kiválasztott felhasználó nem koordinátor.")
                return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        except user_model.DoesNotExist:
            messages.error(request, "A kiválasztott koordinátor nem található.")
            return redirect(COORDINATOR_DASHBOARD_URL_NAME)

        # Továbbítás
        # Forwarding
        coord_request.current_reviewer = new_reviewer
        coord_request.rejection_reason = f"Továbbítva: {forward_reason}" if forward_reason else "Továbbítva"
        coord_request.status = (
            CoordinatorRequest.StatusChoices.PENDING
        )  # Marad pending, csak új reviewer  # Remains pending, only new reviewer
        coord_request.save()

        # Értesítés a beküldőnek (opcionális, de jó tudni, hogy még függőben van)
        # Notification to requester (optional, but good to know it's still pending)
        create_notification(
            recipient=coord_request.requester,
            title="Kérelem továbbítva",
            message=(
                f"A(z) '{coord_request.job_offer.title}' pozícióra vonatkozó koordinátori "
                f"kérelmedet továbbították egy másik koordinátornak "
                f"({new_reviewer.get_full_name() or new_reviewer.username})."
            ),
            category="info",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

        # Értesítés az új reviewernek
        # Notification to new reviewer
        create_notification(
            recipient=new_reviewer,
            title="Új kérelem érkezett (Továbbítva)",
            message=f"Egy koordinátori kérelmet továbbítottak neked elbírálásra: {coord_request.job_offer.title}",
            category="warning",
            link=reverse(COORDINATOR_DASHBOARD_URL_NAME),
        )

        messages.success(
            request,
            f"Kérelmet sikeresen továbbítottad {new_reviewer.get_full_name() or new_reviewer.username} koordinátornak.",
        )
        return redirect(COORDINATOR_DASHBOARD_URL_NAME)


class NotificationListView(LoginRequiredMixin, ListView):
    """
    hu: Felhasználó értesítéseinek listázása.
    en: Listing user notifications.
    """

    model = Notification
    template_name = "internships/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user, is_deleted=False).order_by("-created_at")


@method_decorator(csrf_exempt, name="dispatch")
class MarkAllNotificationsReadView(LoginRequiredMixin, View):
    """
    hu: Az összes értesítés olvasottnak jelölése.
    en: Mark all notifications as read.
    """

    def post(self, request):
        Notification.objects.filter(recipient=request.user, is_read=False, is_deleted=False).update(is_read=True)
        return JsonResponse({"success": True})


@method_decorator(csrf_exempt, name="dispatch")
class MarkNotificationReadView(LoginRequiredMixin, View):
    """
    hu: Értesítés olvasottnak jelölése (API).
    en: Mark notification as read (API).
    """

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user, is_deleted=False)
        notification.is_read = True
        notification.save()
        return JsonResponse({"success": True})


class NotificationUnreadCountView(LoginRequiredMixin, View):
    """
    hu: Visszaadja az olvasatlan értesítések számát JSON formátumban (API).
    en: Returns the number of unread notifications in JSON format (API).
    """

    def get(self, request):
        count = Notification.objects.filter(recipient=request.user, is_read=False, is_deleted=False).count()
        return JsonResponse({"count": count})


@method_decorator(csrf_exempt, name="dispatch")
class DeleteNotificationView(LoginRequiredMixin, View):
    """
    hu: Értesítés törlése (API).
    en: Delete notification (API).
    """

    def post(self, request, pk):
        notification = get_object_or_404(Notification, pk=pk, recipient=request.user, is_deleted=False)
        notification.is_deleted = True
        notification.save()
        return JsonResponse({"success": True})


# Hallgatói cég-regisztráció (Onboarding) nézetek
# Student company registration (Onboarding) views


class CompanyOnboardingListView(StudentRequiredMixin, ListView):
    """
    hu: Hallgató saját cég-regisztrációs kérelmei.
    en: Student's own company onboarding requests.
    """

    model = CompanyOnboarding
    template_name = "internships/student_onboarding_list.html"
    context_object_name = "onboardings"

    def get_queryset(self):
        return CompanyOnboarding.objects.filter(student=self.request.user.student_profile)


class CompanyOnboardingCreateView(StudentRequiredMixin, CreateView):
    """
    hu: Hallgató új cég-regisztrációs kérelmet (propozíciót) nyújthat be.
    en: Student can submit a new company onboarding request (proposal).
    """

    model = CompanyOnboarding
    form_class = CompanyOnboardingForm
    template_name = "internships/company_onboarding_form.html"
    success_url = reverse_lazy("internships:student_application_list")

    def form_valid(self, form):
        form.instance.student = self.request.user.student_profile
        messages.success(
            self.request,
            "A cég regisztrációs kérelmet sikeresen mentettük. A koordinátorok megvizsgálják a kérést.",
        )

        # Mentés után értesítjük az összes koordinátort
        # After saving, we notify all coordinators
        onboarding = form.save()

        coordinators = CoordinatorProfile.objects.select_related("user").all()
        for coord in coordinators:
            create_notification(
                recipient=coord.user,
                title="Új hallgatói cég-propozíció!",
                message=(
                    f"{self.request.user.get_full_name() or self.request.user.username} "
                    f"új gyakorlati helyet javasolt: {onboarding.company_name}"
                ),
                category="info",
                link=reverse(COORDINATOR_ONBOARDING_LIST_URL_NAME),
            )

        return super().form_valid(form)


# Koordinátori cég-regisztráció kezelés
# Coordinator company onboarding management


class CoordinatorCompanyOnboardingListView(CoordinatorRequiredMixin, ListView):
    """
    hu: Koordinátori lista az elbírálásra váró cég-regisztrációkról.
    en: Coordinator list of pending company onboarding requests.
    """

    model = CompanyOnboarding
    template_name = "internships/coordinator_onboarding_list.html"
    context_object_name = "onboardings"

    def get_queryset(self):
        return (
            CompanyOnboarding.objects.filter(status=CompanyOnboarding.StatusChoices.PENDING)
            .select_related("student__user")
        )


class CoordinatorCompanyOnboardingActionView(CoordinatorRequiredMixin, View):
    """
    hu: Koordinátori döntés (jóváhagyás/elutasítás) egy cég-regisztrációról.
    en: Coordinator decision (approve/reject) on a company onboarding request.
    """

    def post(self, request, pk):
        onboarding = get_object_or_404(CompanyOnboarding, pk=pk)
        action = request.POST.get("action")
        reason = request.POST.get("rejection_reason", "").strip()

        if action == "approve":
            onboarding.status = CompanyOnboarding.StatusChoices.APPROVED
            messages.success(request, f"A(z) {onboarding.company_name} kérelmét jóváhagytad.")

            # Értesítés a diáknak
            # Notification to the student
            create_notification(
                recipient=onboarding.student.user,
                title="Cég propozíció jóváhagyva",
                message=(
                    f"A(z) {onboarding.company_name} regisztrációs kérelmedet egy "
                    f"koordinátor jóváhagyta. Hamarosan felvesszük velük a kapcsolatot."
                ),
                category="success",
            )
        elif action == "reject":
            if not reason:
                messages.error(request, "Elutasítás esetén indoklás megadása kötelező.")
                return redirect(COORDINATOR_ONBOARDING_LIST_URL_NAME)

            onboarding.status = CompanyOnboarding.StatusChoices.REJECTED
            onboarding.rejection_reason = reason
            messages.warning(request, f"A(z) {onboarding.company_name} kérelmét elutasítottad.")

            # Értesítés a diáknak
            # Notification to the student
            create_notification(
                recipient=onboarding.student.user,
                title="Cég propozíció elutasítva",
                message=(
                    f"A(z) {onboarding.company_name} regisztrációs kérelmedet sajnos elutasították. Indoklás: {reason}"
                ),
                category="danger",
            )

        onboarding.save()
        return redirect(COORDINATOR_ONBOARDING_LIST_URL_NAME)
