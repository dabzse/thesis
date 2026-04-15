import uuid as uuid_pkg

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from accounts.models import CompanyProfile, PostalCode, StudentProfile

# Create your models here.

ACCEPTED_DISPLAY_LABEL = "Elfogadva"
ACCEPTED_FULL_DISPLAY_LABEL = "Elfogadva (Elkelt)"
CALLED_DISPLAY_LABEL = "Behívva / Elbírálás alatt"
CANCELLED_DISPLAY_LABEL = "Visszavonva"
MODIFIED_OFFER_DISPLAY_LABEL = "Módosult / Visszavont hirdetés"
PENDING_DISPLAY_LABEL = "Bírálatra vár"
REJECTED_DISPLAY_LABEL = "Elutasítva"
RESERVED_DISPLAY_LABEL = "Tartalékolt"
STATUS_VERBOSE_NAME = "Státusz"
WITHDRAWN_AUTO_DISPLAY_LABEL = "Visszavonva (Másik pozícióban elfogadva)"

COMPLETED_DISPLAY_LABEL = "Teljesítve (normál lezárás)"
MUTUAL_MISMATCH_DISPLAY_LABEL = "Kölcsönös tévedés / Nem illeszkedtek össze"
STUDENT_ILLNESS_DISPLAY_LABEL = "Hallgató megbetegedése / Egészségügyi ok"
COMPANY_URGENT_DISPLAY_LABEL = "Cég sürgős igénye miatt lemondás"
OFFER_MODIFIED_DISPLAY_LABEL = "Pozíció feltételei módosultak"
STUDENT_WITHDRAWAL_DISPLAY_LABEL = "Hallgató visszalépett"
COMPANY_WITHDRAWAL_DISPLAY_LABEL = "Cég visszalépett"
OTHER_DISPLAY_LABEL = "Egyéb (lásd megjegyzés)"

RESPONSE_PENDING_DISPLAY_LABEL = "Válaszra vár"

NOTIFICATION_PENDING_DISPLAY_LABEL = "Értesítésre vár"
WITHDRAWN_DISPLAY_LABEL = "Visszavonva"
FORWARDED_DISPLAY_LABEL = "Továbbítva"

INFO_CATEGORY_LABEL = "Információ"
SUCCESS_CATEGORY_LABEL = "Siker"
WARNING_CATEGORY_LABEL = "Figyelmeztetés"
DANGER_CATEGORY_LABEL = "Fontos"

APPROVED_ONBOARDING_DISPLAY_LABEL = "Jóváhagyva (Kapcsolatfelvétel alatt)"
COMPLETED_ONBOARDING_DISPLAY_LABEL = "Beköltöztetve (Regisztráció kész)"

# Mező feliratok  # Field labels
CREATED_AT_LABEL = "Létrehozva"
UPDATED_AT_LABEL = "Módosítva"
DESCRIPTION_LABEL = "Leírás"
REJECTION_REASON_LABEL = "Elutasítás indoklása"
POSITION_LABEL = "Pozíció"
MESSAGE_LABEL = "Üzenet"


class Semester(models.Model):
    """
    HU:
        Szemeszter modell (pl. 2025/2026/2)
        Egyszerre csak egy lehet aktív (is_current=True).
    EN:
        Semester model (e.g. 2025/2026/2)
        Only one can be active at a time (is_current=True).
    """

    name = models.CharField(max_length=50, unique=True, verbose_name="Név", help_text="Pl.: 2025/2026/2")
    is_current = models.BooleanField(default=False, verbose_name="Jelenlegi aktív félév")

    def save(self, *args, **kwargs):
        if self.is_current:
            # Csak egy aktív lehet a rendszerben
            # Only one active can be in the system
            Semester.objects.filter(is_current=True).exclude(pk=self.pk).update(is_current=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return str(self.name)


class JobOffer(models.Model):
    """
    HU:
        Szakmai gyakorlat modellje.
        Jelenleg csak a 'company' profilok hozhatnak létre ilyet.
    EN:
        Professional practice model.
        Currently only 'company' profiles can create these.
    """

    company = models.ForeignKey(CompanyProfile, on_delete=models.RESTRICT, related_name="job_offers")
    title = models.CharField(max_length=200, verbose_name="Cím")
    description = models.TextField(verbose_name=DESCRIPTION_LABEL)

    # HU: A helyszínt itt is ugyanúgy oldjuk meg, mint a profiloknál,
    # hogy precíz lehessen
    # EN: The location is solved here in the same way as in the profiles,
    # so that it can be precise
    postal_code = models.ForeignKey(
        PostalCode,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="Helyszín / Irányítószám",
    )

    is_active = models.BooleanField(default=True, verbose_name="Aktív (jelentkezhető)")

    # Moderációs mezők
    # Moderation fields
    is_approved = models.BooleanField(default=False, verbose_name="Koordinátor által jóváhagyva")

    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_job_offers",
        verbose_name="Jóváhagyta",
    )

    approved_at = models.DateTimeField(null=True, blank=True, verbose_name="Jóváhagyás ideje")

    # Felelős koordinátor
    # Responsible coordinator
    coordinator = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="coordinated_job_offers",
        verbose_name="Felelős koordinátor",
    )

    available_positions = models.PositiveIntegerField(
        default=1,
        verbose_name="Helyek száma",
        help_text="Hány hallgatót várnak erre a pozícióra?",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.company.company_name}"


# Relevancia kulcsszavak az IT matchmaking logikához
# Relevance keyword constants for matching logic
IT_PROGRAM_KEYWORDS = [
    "informatikus",
    "informatika",
    "programtervező",
    "szoftver",
    "rendszergazda",
]
IT_JOB_KEYWORDS = [
    "fejlesztő",
    "developer",
    "dev",
    "mérnök",
    "engineer",
    "tesztelő",
    "adminisztrátor",
    "cyber",
    "data",
    "programozó",
    "coder",
    "webdesign",
    "hálózat",
    "network",
]


class Application(models.Model):
    """
    Hallgatói jelentkezés egy hirdetésre.
    """

    class StatusChoices(models.TextChoices):
        PENDING = "pending", PENDING_DISPLAY_LABEL
        CALLED = "called", CALLED_DISPLAY_LABEL
        RESERVED = "reserved", RESERVED_DISPLAY_LABEL
        ACCEPTED = "accepted", ACCEPTED_FULL_DISPLAY_LABEL
        REJECTED = "rejected", REJECTED_DISPLAY_LABEL
        WITHDRAWN_AUTO = "withdrawn_auto", WITHDRAWN_AUTO_DISPLAY_LABEL
        MODIFIED_OFFER = "modified_offer", MODIFIED_OFFER_DISPLAY_LABEL

    student = models.ForeignKey(StudentProfile, on_delete=models.RESTRICT, related_name="applications")

    job_offer = models.ForeignKey(JobOffer, on_delete=models.RESTRICT, related_name="applications")

    semester = models.ForeignKey(
        Semester,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applications",
        verbose_name="Szemeszter",
    )

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME,
    )

    rejection_reason = models.TextField(blank=True, verbose_name="Elutasítás indoklása (kötelező, ha elutasítva)")

    # Szakmai gyakorlat lezárása és végleges koordinátori hitelesítés
    # Professional practice closure and final coordinator authentication
    class ClosureReasonChoices(models.TextChoices):
        COMPLETED = "completed", COMPLETED_DISPLAY_LABEL
        MUTUAL_MISMATCH = "mutual_mismatch", MUTUAL_MISMATCH_DISPLAY_LABEL
        STUDENT_ILLNESS = "student_illness", STUDENT_ILLNESS_DISPLAY_LABEL
        COMPANY_URGENT = "company_urgent", COMPANY_URGENT_DISPLAY_LABEL
        OFFER_MODIFIED = "offer_modified", OFFER_MODIFIED_DISPLAY_LABEL
        STUDENT_WITHDRAWAL = "student_withdrawal", STUDENT_WITHDRAWAL_DISPLAY_LABEL
        COMPANY_WITHDRAWAL = "company_withdrawal", COMPANY_WITHDRAWAL_DISPLAY_LABEL
        OTHER = "other", OTHER_DISPLAY_LABEL

    coordinator_approved = models.BooleanField(default=False, verbose_name="Koordinátor által véglegesítve")

    coordinator_approved_at = models.DateTimeField(null=True, blank=True, verbose_name="Véglegesítés ideje")

    coordinator_approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_applications",
        verbose_name="Véglegesítette (Koordinátor)",
    )

    coordinator_comment = models.TextField(blank=True, verbose_name="Koordinátori záró megjegyzés")

    closure_reason = models.CharField(
        max_length=30,
        choices=ClosureReasonChoices.choices,
        blank=True,
        verbose_name="Lezárás oka",
        help_text="Választható kategória a koordinátori lezáráskor",
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Jelentkezés ideje")

    updated_at = models.DateTimeField(auto_now=True)

    # Egyedi azonosító a PDF/Biztonsági folyamathoz
    # Unique identifier for PDF/Security process
    uuid_key = models.UUIDField(default=uuid_pkg.uuid4, editable=False, unique=True, null=True)

    class Meta:
        # Egy hallgató csak egyszer jelentkezhet egy adott hirdetésre az adott félévben
        # A student_id, job_offer_id és semester_id hármas kombináció egyedi kell legyen
        # The combination of student_id, job_offer_id and semester_id must be unique
        constraints = [
            models.UniqueConstraint(
                fields=["student", "job_offer", "semester"],
                name="unique_application_per_semester",
            )
        ]

    def clean(self):
        super().clean()
        # Null szemeszter mellett az adatbázis-level unique constraint nem véd,
        # ezért model szinten is tiltjuk a duplikált jelentkezést.
        # With null semester, the DB-level unique constraint doesn't protect,
        # so we also block duplicate applications at model level.
        if self.student_id and self.job_offer_id:
            duplicate_qs = Application.objects.filter(
                student=self.student,
                job_offer=self.job_offer,
            )
            if self.semester_id is None:
                duplicate_qs = duplicate_qs.filter(semester__isnull=True)
            else:
                duplicate_qs = duplicate_qs.filter(semester=self.semester)

            if self.pk:
                duplicate_qs = duplicate_qs.exclude(pk=self.pk)

            if duplicate_qs.exists():
                raise ValidationError("Már létezik Application ilyennel.")

        if self.status == self.StatusChoices.REJECTED and not self.rejection_reason.strip():
            raise ValidationError({"rejection_reason": "Elutasítás esetén kötelező az indoklás megadása!"})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    @property
    def total_verified_hours(self):
        """
        HU: Az összes, munkáltató által már hitelesített óra.
        EN: Total hours already verified by the employer.
        """
        return (
            self.internship_logs.filter(employer_signed=True).aggregate(total=models.Sum("hours_worked"))["total"] or 0
        )

    @property
    def is_completed(self):
        """
        HU: A gyakorlat lezártnak tekinthető, ha a koordinátor lezárta,
            VAGY ha megvan a szükséges óraszám munkáltatói hitelesítéssel.
        EN: The internship can be considered completed if the coordinator closed it,
            OR if the required hours are met with employer verification.
        """
        if self.coordinator_approved:
            return True

        # Ha nincs meg az összes szükséges óra, akkor még nem lezárt (hacsak nem koordinátori döntés)
        # If all necessary hours are not available, it is not yet closed (unless it is a coordinator's decision)
        required = self.student.required_internship_hours
        return self.total_verified_hours >= required

    @property
    def detailed_status_display(self):
        """
        HU: Kiegészített státusz megjelenítés, ami figyelembe veszi a lezártságot is
        EN: Extended status display that also takes finalization into account
        """
        if self.status == self.StatusChoices.ACCEPTED:
            if self.coordinator_approved:
                # Csak akkor "Teljesítve", ha tényleg megvan a szükséges óraszám.
                # Only "Fulfilled" if the required hours are actually met.
                required = self.student.required_internship_hours
                if self.total_verified_hours >= required:
                    return "Lezárva (Teljesítve)"

                # Speciális eset: Ha a koordinátor "Teljesítve"-vel zárta le, de nincs meg az óra,
                # akkor a feliratban jelezzük, hogy valójában nem teljesített / hiányos.
                if self.closure_reason == self.ClosureReasonChoices.COMPLETED:
                    return "Lezárva (Nem teljesített)"

                # Egyéb okok esetén mutassuk a választott okot
                reason_label = self.get_closure_reason_display()
                if reason_label:
                    return f"Lezárva ({reason_label})"
                return "Lezárva"

            if self.is_completed:
                return "Teljesítve (Hitelesítve)"
        return self.get_status_display()

    def __str__(self):
        return f"{self.student.user.username} jelentkezése -> {self.job_offer.title}"


class InternshipLog(models.Model):
    """
    HU:
        Szakmai gyakorlat napi napló bejegyzése.
        Csak ACCEPTED státuszú Application-höz rögzíthető.
    EN:
        Professional practice daily log entry.
        Can only be recorded for ACCEPTED status Application.
    """

    application = models.ForeignKey(
        Application,
        on_delete=models.RESTRICT,
        related_name="internship_logs",
        verbose_name="Jelentkezés (Gyakorlat)",
    )
    date = models.DateField(verbose_name="Munkavégzés napja")
    hours_worked = models.DecimalField(max_digits=4, decimal_places=1, verbose_name="Ledolgozott órák száma")
    description = models.TextField(verbose_name="Beszámoló az aznapi tevékenységekről")

    # Hitelesítési mezők (Student)
    # Authentication fields (Student)
    student_signed = models.BooleanField(default=False, verbose_name="Diák által hitelesítve")
    student_signed_at = models.DateTimeField(null=True, blank=True, verbose_name="Diák hitelesítésének ideje")

    # Hitelesítési mezők (Employer)
    # Authentication fields (Employer)
    employer_signed = models.BooleanField(default=False, verbose_name="Cég által hitelesítve")
    employer_signed_at = models.DateTimeField(null=True, blank=True, verbose_name="Cég hitelesítésének ideje")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Gyakorlati napló bejegyzés"
        verbose_name_plural = "Gyakorlati napló bejegyzések"
        ordering = ["-date", "-created_at"]
        constraints = [models.UniqueConstraint(fields=["application", "date"], name="unique_log_per_day")]

    def clean(self):
        super().clean()
        if getattr(self, "application_id", None) is not None:
            if self.application.status != Application.StatusChoices.ACCEPTED:
                raise ValidationError("Naplóbejegyzést csak 'Elfogadva' státuszú jelentkezéshez lehet rögzíteni.")
            if self.application.coordinator_approved:
                raise ValidationError(
                    "Lezárt gyakorlathoz nem lehet új naplóbejegyzést rögzíteni vagy meglévőt módosítani."
                )
        if self.hours_worked is not None:
            if self.hours_worked > 8:
                raise ValidationError({"hours_worked": "A napi ledolgozott órák száma nem haladhatja meg a 8 órát."})
            if self.hours_worked < 0.5:
                raise ValidationError({"hours_worked": "A napi ledolgozott órák száma minimum 0.5 óra."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Napló: {self.application.student.user.username} - {self.date} ({self.hours_worked} óra)"


class JobOfferInvitation(models.Model):
    """
    HU:
        Cég által küldött meghívó egy hallgatónak egy adott pozícióra.
        A hallgató elfogadhatja vagy elutasíthatja.
    EN:
        Invitation sent by a company to a student for a specific position.
        The student can accept or reject it.
    """

    class StatusChoices(models.TextChoices):
        PENDING = "pending", RESPONSE_PENDING_DISPLAY_LABEL
        ACCEPTED = "accepted", ACCEPTED_DISPLAY_LABEL
        REJECTED = "rejected", REJECTED_DISPLAY_LABEL
        CANCELLED = "cancelled", CANCELLED_DISPLAY_LABEL

    job_offer = models.ForeignKey(
        JobOffer,
        on_delete=models.RESTRICT,
        related_name="invitations",
        verbose_name=POSITION_LABEL,
    )
    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.RESTRICT,
        related_name="job_invitations",
        verbose_name="Hallgató",
    )
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sent_job_invitations",
        verbose_name="Meghívást küldte",
    )

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME,
    )
    message = models.TextField(blank=True, verbose_name=MESSAGE_LABEL)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pozíció meghívó"
        verbose_name_plural = "Pozíció meghívók"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Meghívó: {self.job_offer.title} -> {self.student.user.username} ({self.get_status_display()})"


class CoordinatorRequest(models.Model):
    """
    HU:
        Koordinátori kérelmek kezelése.
        Amikor valaki vállalni szeretné egy JobOffer koordinációját,
        létrejön egy kérelem.
    EN:
        Handling coordinator requests.
        When someone wants to take on the coordination of a JobOffer,
        a request is created.
    """

    class StatusChoices(models.TextChoices):
        PENDING = "pending", NOTIFICATION_PENDING_DISPLAY_LABEL
        ACCEPTED = "accepted", ACCEPTED_DISPLAY_LABEL
        REJECTED = "rejected", REJECTED_DISPLAY_LABEL
        WITHDRAWN = "withdrawn", WITHDRAWN_DISPLAY_LABEL
        FORWARDED = "forwarded", FORWARDED_DISPLAY_LABEL

    job_offer = models.ForeignKey(
        JobOffer,
        on_delete=models.RESTRICT,
        related_name="coordinator_requests",
        verbose_name=POSITION_LABEL,
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.RESTRICT,
        related_name="coordinator_requests_made",
        verbose_name="Kérelmező",
    )

    # HU: Aki jelenleg dönthet a kérelemről
    # (kezdetben a requester, de lehet továbbítani)
    # EN: Who can currently decide on the request
    # (initially the requester, but can be forwarded)
    current_reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.RESTRICT,
        related_name="coordinator_requests_to_review",
        verbose_name="Jelenlegi értékelő",
        null=True,
        blank=True,
    )

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME,
    )

    rejection_reason = models.TextField(blank=True, verbose_name="Elutasítás/Továbbítás indoklása")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Kérelem ideje")
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name="Megoldás ideje")

    class Meta:
        verbose_name = "Koordinátori kérelem"
        verbose_name_plural = "Koordinátori kérelmek"
        ordering = ["-created_at"]

    def __str__(self):
        return (
            f"Koordinátori kérelem: {self.requester.username} -> {self.job_offer.title} ({self.get_status_display()})"
        )


class Notification(models.Model):
    """
    hu: Rendszerértesítések a felhasználók számára.
    en: System notifications for users.
    """

    class CategoryChoices(models.TextChoices):
        INFO = "info", INFO_CATEGORY_LABEL
        SUCCESS = "success", SUCCESS_CATEGORY_LABEL
        WARNING = "warning", WARNING_CATEGORY_LABEL
        DANGER = "danger", DANGER_CATEGORY_LABEL

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.RESTRICT,
        related_name="notifications",
        verbose_name="Címzett",
    )
    title = models.CharField(max_length=200, verbose_name="Cím")
    message = models.TextField(verbose_name=MESSAGE_LABEL)
    link = models.CharField(max_length=500, blank=True, default="", verbose_name="Hivatkozás")
    category = models.CharField(
        max_length=20,
        choices=CategoryChoices.choices,
        default=CategoryChoices.INFO,
        verbose_name="Kategória",
    )

    is_read = models.BooleanField(default=False, verbose_name="Olvasott")
    is_deleted = models.BooleanField(default=False, verbose_name="Törölt")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name=CREATED_AT_LABEL)

    class Meta:
        verbose_name = "Értesítés"
        verbose_name_plural = "Értesítések"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Értesítés: {self.recipient.username} - {self.title}"


class CompanyOnboarding(models.Model):
    """
    hu: Hallgató által kezdeményezett cégregisztráció (Onboarding).
    en: Student-initiated company registration (Onboarding).
    """

    class StatusChoices(models.TextChoices):
        PENDING = "pending", PENDING_DISPLAY_LABEL
        APPROVED = "approved", APPROVED_ONBOARDING_DISPLAY_LABEL
        REJECTED = "rejected", REJECTED_DISPLAY_LABEL
        COMPLETED = "completed", COMPLETED_ONBOARDING_DISPLAY_LABEL

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.RESTRICT,
        related_name="proposed_companies",
        verbose_name="Kezdeményező hallgató",
    )

    # Cég adatai (Feltételezett)
    # Company details (Assumed)
    company_name = models.CharField(max_length=150, verbose_name="Cég neve")
    contact_person = models.CharField(max_length=100, verbose_name="Kapcsolattartó neve")
    contact_email = models.EmailField(verbose_name="Kapcsolattartó e-mail címe")
    contact_phone = models.CharField(max_length=30, blank=True, verbose_name="Kapcsolattartó telefonszáma")
    website = models.URLField(blank=True, verbose_name="Weboldal")
    description = models.TextField(blank=True, verbose_name="Tervezett feladatok / Pozíció leírása")

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME,
    )
    rejection_reason = models.TextField(blank=True, verbose_name=REJECTION_REASON_LABEL)

    created_at = models.DateTimeField(auto_now_add=True, verbose_name=CREATED_AT_LABEL)
    updated_at = models.DateTimeField(auto_now=True, verbose_name=UPDATED_AT_LABEL)

    class Meta:
        verbose_name = "Cég on-the-fly regisztráció"
        verbose_name_plural = "Cég on-the-fly regisztrációk"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Propozíció: {self.company_name} ({self.student.user.username})"
