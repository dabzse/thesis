from django import forms
from .models import StudentProfile, CompanyProfile, CoordinatorProfile

class StudentProfileForm(forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ['study_mode', 'degree_level', 'study_program', 'city', 'graduation_year']
        labels = {
            'study_mode': 'Munkarend',
            'degree_level': 'Képzési szint',
            'study_program': 'Szak',
            'city': 'Város',
            'graduation_year': 'Várható végzés éve'
        }

class CompanyProfileForm(forms.ModelForm):
    class Meta:
        model = CompanyProfile
        fields = ['company_name', 'city']
        labels = {
            'company_name': 'Cég neve',
            'city': 'Város'
        }

class CoordinatorProfileForm(forms.ModelForm):
    class Meta:
        model = CoordinatorProfile
        fields = ['organization', 'title']
        labels = {
            'organization': 'Szervezet / Tanszék',
            'title': 'Titulus / Beosztás'
        }
