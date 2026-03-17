from django import forms

from .models import CompanyProfile, CoordinatorProfile, StudentProfile


class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = [
            "study_mode",
            "degree_level",
            "study_program",
            "postal_code",
            "graduation_year",
        ]
        labels = {
            "study_mode": "Munkarend",
            "degree_level": "Képzési szint",
            "study_program": "Szak",
            "postal_code": "Irányítószám, város",
            "graduation_year": "Várható végzés éve",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.disabled = True
            field.required = False
            field.widget.attrs["readonly"] = True


class CompanyProfileForm(forms.ModelForm):
    class Meta:
        model = CompanyProfile
        fields = ["company_name", "logo", "website", "description", "postal_code"]
        labels = {
            "company_name": "Cég neve",
            "logo": "Céglogó",
            "website": "Weboldal címe",
            "description": "Cégismertető / Bemutatkozás",
            "postal_code": "Székhely (Irányítószám, város)",
        }


class CoordinatorProfileForm(forms.ModelForm):
    class Meta:
        model = CoordinatorProfile
        fields = ["organization", "title"]
        labels = {"organization": "Szervezet / Tanszék", "title": "Titulus / Beosztás"}
