from django.db import models
from django.core.exceptions import ValidationError
from accounts.models import CompanyProfile, PostalCode, StudentProfile

# Create your models here.

class JobOffer(models.Model):
    """
    Szakmai gyakorlat modellje.
    Jelenleg csak a 'company' profilok hozhatnak létre ilyet.
    """
    company = models.ForeignKey(CompanyProfile, on_delete=models.CASCADE, related_name='job_offers')
    title = models.CharField(max_length=200, verbose_name="Cím")
    description = models.TextField(verbose_name="Leírás")

    # A helyszínt itt is ugyanúgy oldjuk meg, mint a profiloknál, hogy precíz lehessen
    postal_code = models.ForeignKey(PostalCode, on_delete=models.PROTECT, null=True, blank=True, verbose_name="Helyszín / Irányítószám")

    is_active = models.BooleanField(default=True, verbose_name="Aktív (jelentkezhető)")
    is_approved = models.BooleanField(default=False, verbose_name="Koordinátor által jóváhagyva")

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
        ACCEPTED = 'accepted', 'Elfogadva / Behívva'
        REJECTED = 'rejected', 'Elutasítva'

    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, related_name='applications')
    job_offer = models.ForeignKey(JobOffer, on_delete=models.CASCADE, related_name='applications')

    status = models.CharField(
        max_length=20,
        choices=StatusChoices.choices,
        default=StatusChoices.PENDING,
        verbose_name="Státusz"
    )

    rejection_reason = models.TextField(
        blank=True,
        verbose_name="Elutasítás indoklása (kötelező, ha elutasítva)"
    )

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Jelentkezés ideje")
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Egy hallgató csak egyszer jelentkezhet egy adott hirdetésre
        constraints = [
            models.UniqueConstraint(fields=['student', 'job_offer'], name='unique_application')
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
