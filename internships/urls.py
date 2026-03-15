from django.urls import path
from . import views

app_name = 'internships'

urlpatterns = [
    # Céges oldal  # Company side
    path('jobs/', views.JobOfferListView.as_view(), name='joboffer_list'),
    path('company/applicants/', views.CompanyApplicantOverviewView.as_view(), name='company_applicant_overview'),
    path('company/worklogs/', views.CompanyWorklogOverviewView.as_view(), name='company_worklog_overview'),
    path('company/worklogs/closed/', views.CompanyClosedWorklogOverviewView.as_view(), name='company_closed_worklog_overview'),
    path('students/', views.StudentBrowseView.as_view(), name='student_browse'),
    path('jobs/new/', views.JobOfferCreateView.as_view(), name='joboffer_create'),
    path('jobs/<int:pk>/edit/', views.JobOfferUpdateView.as_view(), name='joboffer_update'),
    path('jobs/<int:pk>/applicants/', views.JobOfferApplicantListView.as_view(), name='joboffer_applicants'),
    path('jobs/<int:pk>/applicants/<int:app_id>/update-status/', views.UpdateApplicationStatusView.as_view(), name='update_application_status'),
    path('applicants/<int:application_id>/logs/', views.EmployerInternshipLogListView.as_view(), name='employer_internship_logs'),

    # Hitelesítés API (Közös diák-céges)  # Authentication API (Common student-company)
    path('logs/<int:log_id>/signature/', views.SignatureGenerateVerifyView.as_view(), name='signature_api'),

    # Hallgatói oldal  # Student side
    path('browse/', views.StudentJobOfferListView.as_view(), name='joboffer_browse'),
    path('browse/<int:pk>/', views.StudentJobOfferDetailView.as_view(), name='joboffer_detail'),
    path('browse/<int:pk>/recommend/', views.RecommendJobView.as_view(), name='recommend_job'),
    path('jobs/<int:pk>/apply/', views.ApplicationCreateView.as_view(), name='apply_for_job'),
    path('my-applications/', views.StudentApplicationListView.as_view(), name='student_application_list'),
    path('my-applications/<int:application_id>/logs/', views.InternshipLogListView.as_view(), name='student_internship_logs'),
    path('my-applications/<int:application_id>/logs/new/', views.InternshipLogCreateView.as_view(), name='student_internship_log_create'),
    path('logs/<int:pk>/edit/', views.InternshipLogUpdateView.as_view(), name='student_internship_log_update'),
    path('onboarding/', views.CompanyOnboardingListView.as_view(), name='student_onboarding_list'),
    path('onboarding/new/', views.CompanyOnboardingCreateView.as_view(), name='company_onboarding_create'),

    # Moderáció  # Moderation
    path('coordinator/dashboard/', views.CoordinatorDashboardView.as_view(), name='coordinator_dashboard'),
    path('coordinator/delegation/', views.CoordinatorDelegationUpdateView.as_view(), name='coordinator_delegation'),
    path('coordinator/transfer-company/', views.CompanyTransferView.as_view(), name='company_transfer'),
    path('coordinator/transfer-job/', views.JobOfferTransferView.as_view(), name='joboffer_transfer'),
    path('coordinator/applications/<int:application_id>/logs/', views.CoordinatorInternshipLogListView.as_view(), name='coordinator_internship_logs'),
    path('coordinator/applications/<int:application_id>/logs/finalize/', views.CoordinatorInternshipLogFinalizeView.as_view(), name='coordinator_internship_log_finalize'),
    path('logs/<int:application_id>/print/', views.InternshipLogPDFPrintView.as_view(), name='internship_log_print'),
    path('moderation/', views.JobOfferModerationListView.as_view(), name='moderation_list'),
    path('moderation/<int:pk>/', views.CoordinatorJobOfferDetailView.as_view(), name='moderation_detail'),
    path('moderation/<int:pk>/action/', views.JobOfferApproveView.as_view(), name='moderation_action'),

    # Koordinátori kérelmek  # Coordinator requests
    path('coordinator/volunteer/<int:pk>/', views.VolunteerAsCoordinatorView.as_view(), name='volunteer_coordinator'),
    path('coordinator/request/<int:pk>/accept/', views.AcceptCoordinatorRequestView.as_view(), name='accept_coordinator_request'),
    path('coordinator/request/<int:pk>/reject/', views.RejectCoordinatorRequestView.as_view(), name='reject_coordinator_request'),
    path('coordinator/request/<int:pk>/forward/', views.ForwardCoordinatorRequestView.as_view(), name='forward_coordinator_request'),
    path('coordinator/onboarding/', views.CoordinatorCompanyOnboardingListView.as_view(), name='coordinator_onboarding_list'),
    path('coordinator/onboarding/<int:pk>/action/', views.CoordinatorCompanyOnboardingActionView.as_view(), name='coordinator_onboarding_action'),

    # Értesítések  # Notifications
    path('notifications/', views.NotificationListView.as_view(), name='notification_list'),
    path('notifications/read-all/', views.MarkAllNotificationsReadView.as_view(), name='mark_all_notifications_read'),
    path('notifications/<int:pk>/read/', views.MarkNotificationReadView.as_view(), name='mark_notification_read'),
    path('notifications/unread-count/', views.NotificationUnreadCountView.as_view(), name='notification_unread_count'),
    path('notifications/<int:pk>/delete/', views.DeleteNotificationView.as_view(), name='delete_notification'),
]
