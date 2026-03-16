from crispy_forms.helper import FormHelper
from crispy_forms.layout import Field, Layout
from django import forms
from django.contrib.auth import get_user_model

from accounts.models import CompanyProfile, CoordinatorProfile

from .models import Application, CompanyOnboarding, InternshipLog, JobOffer

User = get_user_model()


class JobOfferForm(forms.ModelForm):
    class Meta:
        model = JobOffer
        fields = [
            "title",
            "description",
            "postal_code",
            "available_positions",
            "is_active",
        ]

        labels = {
            "title": "Gyakorlati pozíció címe",
            "description": "Leírás",
            "postal_code": "Helyszín (Irányítószám, Város)",
            "available_positions": "Helyek száma (Fő)",
            "is_active": "Aktív gyakorlati pozíció (jelentkezők fogadása)",
        }

        help_texts = {
            "is_active": "Vedd ki a pipát, ha már betelt a gyakorlati pozíció \
            és nem kérsz több jelentkezőt."
        }


class ApplicationStatusUpdateForm(forms.ModelForm):
    class Meta:
        model = Application

        fields = ["status", "rejection_reason"]

        labels = {
            "status": "Jelentkezés státusza",
            "rejection_reason": "Indoklás (Kötelező elutasítás esetén)",
        }

        widgets = {
            "rejection_reason": forms.Textarea(
                attrs={"rows": 5, "placeholder": "Ide írhatod az elutasítás okát..."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Belső használatú státuszok, ne lehessen kézzel kiválasztani
        self.fields["status"].choices = [
            (choice.value, choice.label)
            for choice in Application.StatusChoices
            if choice.value
            not in [
                Application.StatusChoices.WITHDRAWN_AUTO,
                Application.StatusChoices.MODIFIED_OFFER,
            ]
        ]


class InternshipLogForm(forms.ModelForm):
    class Meta:
        model = InternshipLog
        fields = ["date", "hours_worked", "description"]

        widgets = {
            "date": forms.DateInput(
                attrs={
                    "type": "text",  # flatpickr/datepicker in the frontend
                    "class": "datepicker-input",
                    "placeholder": "ÉÉÉÉ.HH.NN",
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Röviden írd le az aznapi tevékenységeidet...",
                }
            ),
            "hours_worked": forms.NumberInput(
                attrs={"step": "0.5", "min": "0.5", "max": "8"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.layout = Layout(
            Field("date", css_class="datepicker-input"),
            Field("hours_worked", max="8"),
            Field("description"),
        )

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get("date")
        application = getattr(self.instance, "application", None)

        if date and application:
            # HU: Ellenőrzi, hogy létezik-e már bejegyzés ehhez a jelentkezéshez
            # és naphoz, kivéve a jelenlegi példányt, ha szerkesztés van
            # EN: Checks if an entry already exists for this application and date,
            # excluding the current instance if it is being edited
            qs = InternshipLog.objects.filter(application=application, date=date)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(
                    "Már létezik Gyakorlati napló bejegyzés ilyennel: "
                    "Jelentkezés (Gyakorlat) és Munkavégzés napja."
                )

        return cleaned_data


class CoordinatorDelegationForm(forms.ModelForm):
    class Meta:
        model = CoordinatorProfile
        fields = ["delegates"]
        labels = {"delegates": "Kiválasztott helyettesítők"}
        widgets = {"delegates": forms.SelectMultiple(attrs={"class": "form-select"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            # Ne választhassa ki saját magát
            self.fields["delegates"].queryset = CoordinatorProfile.objects.exclude(
                pk=self.instance.pk
            )


class JobOfferTransferForm(forms.Form):
    job_offer = forms.ModelChoiceField(
        queryset=JobOffer.objects.none(),
        label="Átadni kívánt pozíció (Cég - Pozíció)",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    new_coordinator = forms.ModelChoiceField(
        queryset=User.objects.filter(user_type__code="coordinator"),
        label="Új (átvevő) koordinátor",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, my_jobs_qs, current_user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["job_offer"].queryset = my_jobs_qs
        self.fields["new_coordinator"].queryset = User.objects.filter(
            user_type__code="coordinator"
        ).exclude(pk=current_user.pk)


class CompanyTransferForm(forms.Form):
    company = forms.ModelChoiceField(
        queryset=CompanyProfile.objects.none(),
        label="Átadni kívánt cég",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    new_coordinator = forms.ModelChoiceField(
        queryset=User.objects.filter(user_type__code="coordinator"),
        label="Új (átvevő) koordinátor",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, my_companies_qs, current_user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["company"].queryset = my_companies_qs
        self.fields["new_coordinator"].queryset = User.objects.filter(
            user_type__code="coordinator"
        ).exclude(pk=current_user.pk)


class CompanyOnboardingForm(forms.ModelForm):
    """
    hu: Hallgatói form nem létező cég felvételéhez.
    en: Student form for onboarding a non-existent company.
    """

    class Meta:
        model = CompanyOnboarding
        fields = [
            "company_name",
            "website",
            "contact_person",
            "contact_email",
            "contact_phone",
            "description",
        ]

        widgets = {
            "description": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Milyen pozícióban fogsz dolgozni?"
                    "Mire számíthatsz?",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()

        # HU: A form tag-et nem rendereljük, hanem kézzel a template-ben,
        # hogy rugalmasabb legyen a dolog
        # EN: We don't render the form tag, but manually in the template,
        # to make it more flexible
        self.helper.form_tag = False
