from django import forms
from crispy_forms.helper import FormHelper
from crispy_forms.layout import Layout, Field
from .models import JobOffer, Application, InternshipLog

class JobOfferForm(forms.ModelForm):
    class Meta:
        model = JobOffer
        fields = ['title', 'description', 'postal_code', 'available_positions', 'is_active']

        labels = {
            'title': 'Gyakorlati pozíció címe',
            'description': 'Leírás',
            'postal_code': 'Helyszín (Irányítószám, Város)',
            'available_positions': 'Helyek száma (Fő)',
            'is_active': 'Aktív gyakorlati pozíció (jelentkezők fogadása)'
        }

        help_texts = {
            'is_active': 'Vedd ki a pipát, ha már betelt a gyakorlati pozíció és nem kérsz több jelentkezőt.'
        }


class ApplicationStatusUpdateForm(forms.ModelForm):
    class Meta:
        model = Application

        fields = ['status', 'rejection_reason']

        labels = {
            'status': 'Jelentkezés státusza',
            'rejection_reason': 'Indoklás (Kötelező elutasítás esetén)'
        }

        widgets = {
            'rejection_reason': forms.Textarea(
                attrs={
                    'rows': 5,
                    'placeholder': 'Ide írhatod az elutasítás okát...'
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Belső használatú státuszok, ne lehessen kézzel kiválasztani
        self.fields['status'].choices = [
            (choice.value, choice.label)
            for choice in Application.StatusChoices
            if choice.value not in [Application.StatusChoices.WITHDRAWN_AUTO, Application.StatusChoices.MODIFIED_OFFER]
        ]

class InternshipLogForm(forms.ModelForm):
    class Meta:
        model = InternshipLog
        fields = ['date', 'hours_worked', 'description']

        widgets = {
            'date': forms.DateInput(attrs={
                'type': 'text',  # We use text + flatpickr/datepicker in the frontend
                'class': 'datepicker-input',
                'placeholder': 'ÉÉÉÉ.HH.NN'
            }),
            'description': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': 'Röviden írd le az aznapi tevékenységeidet...'
            }),
            'hours_worked': forms.NumberInput(attrs={
                'step': '0.5',
                'min': '0.5',
                'max': '8'
            })
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_tag = False
        self.helper.layout = Layout(
            Field('date', css_class='datepicker-input'),
            Field('hours_worked', max='8'),
            Field('description')
        )

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get("date")
        application = getattr(self.instance, 'application', None)

        if date and application:
            # Ellenőrzi, hogy létezik-e már bejegyzés ehhez a jelentkezéshez és naphoz, kivéve a jelenlegi példányt, ha szerkesztés van
            qs = InternshipLog.objects.filter(application=application, date=date)
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError("Már létezik Gyakorlati napló bejegyzés ilyennel: Jelentkezés (Gyakorlat) és Munkavégzés napja.")

        return cleaned_data
