from django.db import models
from django.core.exceptions import ValidationError
from django.conf import settings
from accounts.models import CompanyProfile, PostalCode, StudentProfile

# Create your models here.

STATUS_VERBOSE_NAME = "Státusz"
REJECTED_DISPLAY_LABEL = "Elutasítva"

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
    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name='job_offers')
    title = models.CharField(max_length=200, verbose_name="Cím")
    description = models.TextField(verbose_name="Leírás")

    # A helyszínt itt is ugyanúgy oldjuk meg, mint a profiloknál, hogy precíz lehessen
    # The location is solved here in the same way as in the profiles, so that it can be precise
    postal_code = models.ForeignKey(PostalCode, on_delete=models.PROTECT, null=True, blank=True, verbose_name="Helyszín / Irányítószám")

    is_active = models.BooleanField(default=True, verbose_name="Aktív (jelentkezhető)")

    # Moderációs mezők
    # Moderation fields
    is_approved = models.BooleanField(default=False, verbose_name="Koordinátor által jóváhagyva")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_job_offers', verbose_name="Jóváhagyta")
    approved_at = models.DateTimeField(null=True, blank=True, verbose_name="Jóváhagyás ideje")

    # Felelős koordinátor
    # Responsible coordinator
    coordinator = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='coordinated_job_offers', verbose_name="Felelős koordinátor")

    available_positions = models.PositiveIntegerField(default=1, verbose_name="Helyek száma", help_text="Hány hallgatót várnak erre a pozícióra?")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.company.company_name}"


class Application(models.Model):
    """
    Hallgatói jelentkezés egy hirdetésre.
    """
    class StatusChoices(models.TextChoices):
        PENDING = 'pending', 'Bírálatra vár'
        CALLED = 'called', 'Behívva / Elbírálás alatt'
        RESERVED = 'reserved', 'Tartalékolt'
        ACCEPTED = 'accepted', 'Elfogadva (Elkelt)'
        REJECTED = 'rejected', REJECTED_DISPLAY_LABEL
        WITHDRAWN_AUTO = 'withdrawn_auto', 'Visszavonva (Másik pozícióban elfogadva)'
        MODIFIED_OFFER = 'modified_offer', 'Módosult / Visszavont hirdetés'

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='applications')
    job_offer = models.ForeignKey(JobOffer, on_delete=models.CASCADE, related_name='applications')
    semester = models.ForeignKey(Semester, on_delete=models.PROTECT, null=True, blank=True, related_name='applications', verbose_name="Szemeszter")

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME
    )

    rejection_reason = models.TextField(
        blank=True,
        verbose_name="Elutasítás indoklása (kötelező, ha elutasítva)"
    )

    # Szakmai gyakorlat lezárása és végleges koordinátori hitelesítés
    # Professional practice closure and final coordinator authentication
    class ClosureReasonChoices(models.TextChoices):
        COMPLETED = 'completed', 'Teljesítve (normál lezárás)'
        MUTUAL_MISMATCH = 'mutual_mismatch', 'Kölcsönös tévedés / Nem illeszkedtek össze'
        STUDENT_ILLNESS = 'student_illness', 'Hallgató megbetegedése / Egészségügyi ok'
        COMPANY_URGENT = 'company_urgent', 'Cég sürgős igénye miatt lemondás'
        OFFER_MODIFIED = 'offer_modified', 'Pozíció feltételei módosultak'
        STUDENT_WITHDRAWAL = 'student_withdrawal', 'Hallgató visszalépett'
        COMPANY_WITHDRAWAL = 'company_withdrawal', 'Cég visszalépett'
        OTHER = 'other', 'Egyéb (lásd megjegyzés)'

    coordinator_approved = models.BooleanField(default=False, verbose_name="Koordinátor által véglegesítve")
    coordinator_approved_at = models.DateTimeField(null=True, blank=True, verbose_name="Véglegesítés ideje")
    coordinator_comment = models.TextField(blank=True, verbose_name="Koordinátori záró megjegyzés")
    closure_reason = models.CharField(
        max_length=30,
        choices=ClosureReasonChoices.choices,
        blank=True,
        verbose_name="Lezárás oka",
        help_text="Választható kategória a koordinátori lezáráskor"
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Jelentkezés ideje")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Egy hallgató csak egyszer jelentkezhet egy adott hirdetésre az adott félévben
        # A student_id, job_offer_id és semester_id hármas kombináció egyedi kell legyen
        # The combination of student_id, job_offer_id and semester_id must be unique
        constraints = [
            models.UniqueConstraint(fields=['student', 'job_offer', 'semester'], name='unique_application_per_semester')
        ]

    def clean(self):
        super().clean()
        if self.status == self.StatusChoices.REJECTED and not self.rejection_reason.strip():
            raise ValidationError({
                'rejection_reason': 'Elutasítás esetén kötelező az indoklás megadása!'
            })

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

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
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='internship_logs', verbose_name="Jelentkezés (Gyakorlat)")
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
        ordering = ['-date', '-created_at']
        constraints = [
            models.UniqueConstraint(fields=['application', 'date'], name='unique_log_per_day')
        ]

    def clean(self):
        super().clean()
        if getattr(self, 'application_id', None) is not None:
            if self.application.status != Application.StatusChoices.ACCEPTED:
                raise ValidationError("Naplóbejegyzést csak 'Elfogadva' státuszú jelentkezéshez lehet rögzíteni.")
        if self.hours_worked is not None:
            if self.hours_worked > 8:
                raise ValidationError({'hours_worked': 'A napi ledolgozott órák száma nem haladhatja meg a 8 órát.'})
            if self.hours_worked < 0.5:
                raise ValidationError({'hours_worked': 'A napi ledolgozott órák száma minimum 0.5 óra.'})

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
        PENDING = 'pending', 'Válaszra vár'
        ACCEPTED = 'accepted', 'Elfogadva'
        REJECTED = 'rejected', REJECTED_DISPLAY_LABEL
        CANCELLED = 'cancelled', 'Visszavonva'

    job_offer = models.ForeignKey(JobOffer, on_delete=models.CASCADE, related_name='invitations', verbose_name="Pozíció")
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='job_invitations', verbose_name="Hallgató")
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='sent_job_invitations', verbose_name="Meghívást küldte")

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME
    )
    message = models.TextField(blank=True, verbose_name="Üzenet")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    responded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Pozíció meghívó"
        verbose_name_plural = "Pozíció meghívók"
        ordering = ['-created_at']

    def __str__(self):
        return f"Meghívó: {self.job_offer.title} -> {self.student.user.username} ({self.get_status_display()})"


class CoordinatorRequest(models.Model):
    """
        HU:
            Koordinátori kérelmek kezelése.
            Amikor valaki vállalni szeretné egy JobOffer koordinációját, létrejön egy kérelem.
        EN:
            Handling coordinator requests.
            When someone wants to take on the coordination of a JobOffer, a request is created.
    """
    class StatusChoices(models.TextChoices):
        PENDING = 'pending', 'Értesítésre vár'
        ACCEPTED = 'accepted', 'Elfogadva'
        REJECTED = 'rejected', REJECTED_DISPLAY_LABEL
        WITHDRAWN = 'withdrawn', 'Visszavonva'
        FORWARDED = 'forwarded', 'Továbbítva'

    job_offer = models.ForeignKey(JobOffer, on_delete=models.CASCADE, related_name='coordinator_requests', verbose_name="Pozíció")
    requester = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coordinator_requests_made', verbose_name="Kérelmező")

    # Aki jelenleg dönthet a kérelemről (kezdetben a requester, de lehet továbbítani)
    current_reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coordinator_requests_to_review', verbose_name="Jelenlegi értékelő", null=True, blank=True)

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name=STATUS_VERBOSE_NAME
    )

    rejection_reason = models.TextField(blank=True, verbose_name="Elutasítás/Továbbítás indoklása")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Kérelem ideje")
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True, verbose_name="Megoldás ideje")

    class Meta:
        verbose_name = "Koordinátori kérelem"
        verbose_name_plural = "Koordinátori kérelmek"
        ordering = ['-created_at']

    def __str__(self):
        return f"Koordinátori kérelem: {self.requester.username} -> {self.job_offer.title} ({self.get_status_display()})"

class Notification(models.Model):
    """
        hu: Rendszerértesítések a felhasználók számára.
        en: System notifications for users.
    """
    class CategoryChoices(models.TextChoices):
        INFO = 'info', 'Információ'
        SUCCESS = 'success', 'Siker'
        WARNING = 'warning', 'Figyelmeztetés'
        DANGER = 'danger', 'Fontos'

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='notifications', verbose_name="Címzett")
    title = models.CharField(max_length=200, verbose_name="Cím")
    message = models.TextField(verbose_name="Üzenet")
    link = models.CharField(max_length=500, blank=True, default='', verbose_name="Hivatkozás")
    category = models.CharField(max_length=20, choices=CategoryChoices.choices, default=CategoryChoices.INFO, verbose_name="Kategória")

    is_read = models.BooleanField(default=False, verbose_name="Olvasott")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Létrehozva")

    class Meta:
        verbose_name = "Értesítés"
        verbose_name_plural = "Értesítések"
        ordering = ['-created_at']

    def __str__(self):
        return f"Értesítés: {self.recipient.username} - {self.title}"
