from django.db import models
from accounts.models import CompanyProfile, PostalCode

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

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.title} - {self.company.company_name}"
