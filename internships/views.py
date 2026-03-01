from django.urls import reverse_lazy
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.views.generic import ListView, CreateView, UpdateView
from .models import JobOffer
from .forms import JobOfferForm


class CompanyRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.user_type.code == 'company'


class JobOfferListView(CompanyRequiredMixin, ListView):
    model = JobOffer
    template_name = 'internships/joboffer_list.html'
    context_object_name = 'job_offers'

    def get_queryset(self):
        return JobOffer.objects.filter(company=self.request.user.company_profile).order_by('-created_at')


class JobOfferCreateView(CompanyRequiredMixin, CreateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = 'internships/joboffer_form.html'
    success_url = reverse_lazy('internships:joboffer_list')

    def form_valid(self, form):
        form.instance.company = self.request.user.company_profile
        messages.success(self.request, "Az álláshirdetés sikeresen létrehozva!")
        return super().form_valid(form)


class JobOfferUpdateView(CompanyRequiredMixin, UpdateView):
    model = JobOffer
    form_class = JobOfferForm
    template_name = 'internships/joboffer_form.html'
    success_url = reverse_lazy('internships:joboffer_list')

    def get_queryset(self):
        # Csak a saját hirdetéseit szerkesztheti
        return JobOffer.objects.filter(company=self.request.user.company_profile)

    def form_valid(self, form):
        messages.success(self.request, "Az álláshirdetés sikeresen frissítve!")
        return super().form_valid(form)
