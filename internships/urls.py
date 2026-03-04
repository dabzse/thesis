from django.urls import path
from . import views

app_name = 'internships'

urlpatterns = [
    # Céges oldal
    path('jobs/', views.JobOfferListView.as_view(), name='joboffer_list'),
    path('jobs/new/', views.JobOfferCreateView.as_view(), name='joboffer_create'),
    path('jobs/<int:pk>/edit/', views.JobOfferUpdateView.as_view(), name='joboffer_update'),
    path('jobs/<int:pk>/applicants/', views.JobOfferApplicantListView.as_view(), name='joboffer_applicants'),
    path('jobs/<int:pk>/applicants/<int:app_id>/update-status/', views.UpdateApplicationStatusView.as_view(), name='update_application_status'),

    # Hallgatói oldal
    path('browse/', views.StudentJobOfferListView.as_view(), name='joboffer_browse'),
    path('browse/<int:pk>/', views.StudentJobOfferDetailView.as_view(), name='joboffer_detail'),
    path('jobs/<int:pk>/apply/', views.ApplicationCreateView.as_view(), name='apply_for_job'),
    path('my-applications/', views.StudentApplicationListView.as_view(), name='student_application_list'),
    # Moderáció
    path('coordinator/dashboard/', views.CoordinatorDashboardView.as_view(), name='coordinator_dashboard'),
    path('moderation/', views.JobOfferModerationListView.as_view(), name='moderation_list'),
    path('moderation/<int:pk>/', views.CoordinatorJobOfferDetailView.as_view(), name='moderation_detail'),
    path('moderation/<int:pk>/action/', views.JobOfferApproveView.as_view(), name='moderation_action'),
]
