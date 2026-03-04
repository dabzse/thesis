from django import forms
from .models import JobOffer, Application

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
