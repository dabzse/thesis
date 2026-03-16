from django.contrib import admin

from .models import (
    Application,
    CoordinatorRequest,
    InternshipLog,
    JobOffer,
    JobOfferInvitation,
    Semester,
)

# Register your models here.


@admin.register(Semester)
class SemesterAdmin(admin.ModelAdmin):
    list_display = ["name", "is_current"]
    list_filter = ["is_current"]


@admin.register(JobOffer)
class JobOfferAdmin(admin.ModelAdmin):
    list_display = [
        "title",
        "company",
        "is_approved",
        "approved_by",
        "coordinator",
        "is_active",
        "created_at",
    ]
    list_filter = ["is_approved", "is_active"]
    search_fields = ["title", "company__company_name"]


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ["student", "job_offer", "status", "semester", "created_at"]
    list_filter = ["status", "semester"]
    search_fields = ["student__user__username", "job_offer__title"]


@admin.register(InternshipLog)
class InternshipLogAdmin(admin.ModelAdmin):
    list_display = [
        "application",
        "date",
        "hours_worked",
        "student_signed",
        "employer_signed",
    ]
    list_filter = ["student_signed", "employer_signed", "date"]


@admin.register(CoordinatorRequest)
class CoordinatorRequestAdmin(admin.ModelAdmin):
    list_display = [
        "job_offer",
        "requester",
        "current_reviewer",
        "status",
        "created_at",
    ]
    list_filter = ["status", "created_at"]
    search_fields = ["job_offer__title", "requester__username"]


@admin.register(JobOfferInvitation)
class JobOfferInvitationAdmin(admin.ModelAdmin):
    list_display = [
        "job_offer",
        "student",
        "status",
        "invited_by",
        "created_at",
        "responded_at",
    ]
    list_filter = ["status", "created_at"]
    search_fields = [
        "job_offer__title",
        "student__user__username",
        "student__user__email",
    ]
