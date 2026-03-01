from django.urls import path
from . import views

app_name = 'internships'

urlpatterns = [
    path('jobs/', views.JobOfferListView.as_view(), name='joboffer_list'),
    path('jobs/new/', views.JobOfferCreateView.as_view(), name='joboffer_create'),
    path('jobs/<int:pk>/edit/', views.JobOfferUpdateView.as_view(), name='joboffer_update'),
]
