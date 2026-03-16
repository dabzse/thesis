from .models import Application, CompanyOnboarding, InternshipLog, Notification

ACTIVE_REVIEW_APPLICATION_STATUSES = [
    Application.StatusChoices.PENDING,
    Application.StatusChoices.CALLED,
    Application.StatusChoices.RESERVED,
]


def company_navigation_context(request):
    user = getattr(request, "user", None)
    user_type = getattr(getattr(user, "user_type", None), "code", None)

    if (
        not getattr(user, "is_authenticated", False)
        or user_type != "company"
        or not hasattr(user, "company_profile")
    ):
        return {}

    company_profile = user.company_profile

    return {
        "company_nav": {
            "review_applications_count": Application.objects.filter(
                job_offer__company=company_profile,
                job_offer__is_approved=True,
                status__in=ACTIVE_REVIEW_APPLICATION_STATUSES,
            ).count(),
            "pending_worklogs_count": InternshipLog.objects.filter(
                application__job_offer__company=company_profile,
                application__status=Application.StatusChoices.ACCEPTED,
                student_signed=True,
                employer_signed=False,
            ).count(),
        }
    }


def notification_context(request):
    user = getattr(request, "user", None)

    if not getattr(user, "is_authenticated", False):
        return {}

    return {
        "unread_notifications_count": Notification.objects.filter(
            recipient=user, is_read=False, is_deleted=False
        ).count()
    }


def coordinator_navigation_context(request):
    user = getattr(request, "user", None)
    user_type = getattr(getattr(user, "user_type", None), "code", None)

    if not getattr(user, "is_authenticated", False) or (
        user_type != "coordinator" and not user.is_staff
    ):
        return {}

    return {
        "coordinator_nav": {
            "pending_onboarding_count": CompanyOnboarding.objects.filter(
                status=CompanyOnboarding.StatusChoices.PENDING
            ).count()
        }
    }
