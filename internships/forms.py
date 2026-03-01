from django import forms
from .models import JobOffer

class JobOfferForm(forms.ModelForm):
    class Meta:
        model = JobOffer
        fields = ['title', 'description', 'postal_code', 'is_active']
        labels = {
            'title': 'Hirdetés címe',
            'description': 'Leírás',
            'postal_code': 'Helyszín (Irányítószám, Város)',
            'is_active': 'Aktív hirdetés (jelentkezők fogadása)'
        }
        help_texts = {
            'is_active': 'Vedd ki a pipát, ha már betelt a pozíció és nem kérsz több jelentkezőt.'
        }
