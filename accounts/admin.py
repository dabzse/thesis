from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    City,
    CompanyProfile,
    CoordinatorProfile,
    Country,
    DegreeLevel,
    PostalCode,
    Region,
    StudentProfile,
    StudyMode,
    StudyProgram,
    User,
    UserType,
)


# Földrajzi adatok
@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_still_exists")
    search_fields = ("code", "name")


@admin.register(Region)
class RegionAdmin(admin.ModelAdmin):
    list_display = ("name", "country")
    search_fields = ("name",)


@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ("name", "region", "country")
    search_fields = ("name",)


@admin.register(PostalCode)
class PostalCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "city")
    search_fields = ("code", "city__name")


# Szótárak / Kapcsolótáblák
admin.site.register(UserType)
admin.site.register(StudyMode)
admin.site.register(DegreeLevel)
admin.site.register(StudyProgram)


# Profil Inlines a UserAdmin-hoz
class StudentProfileInline(admin.StackedInline):
    model = StudentProfile
    can_delete = False
    verbose_name_plural = "Student Profile"
    fk_name = "user"


class CompanyProfileInline(admin.StackedInline):
    model = CompanyProfile
    can_delete = False
    verbose_name_plural = "Company Profile"
    fk_name = "user"


class CoordinatorProfileInline(admin.StackedInline):
    model = CoordinatorProfile
    can_delete = False
    verbose_name_plural = "Coordinator Profile"
    fk_name = "user"


# Custom User Admin
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "user_type",
        "is_active",
        "is_staff",
        "is_deleted",
    )
    list_filter = ("user_type", "is_active", "is_staff", "is_deleted")
    search_fields = ("username", "email")

    fieldsets = UserAdmin.fieldsets + (
        ("Extra Fields", {"fields": ("user_type", "phone_number", "is_deleted")}),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Extra Fields", {"fields": ("user_type", "phone_number")}),
    )

    def get_inline_instances(self, request, obj=None):
        if not obj:
            return []

        inlines = []
        if obj.user_type and obj.user_type.code == "student":
            if hasattr(obj, "student_profile"):
                inlines.append(StudentProfileInline(self.model, self.admin_site))
        elif obj.user_type and obj.user_type.code == "company":
            if hasattr(obj, "company_profile"):
                inlines.append(CompanyProfileInline(self.model, self.admin_site))
        elif obj.user_type and obj.user_type.code == "coordinator":
            if hasattr(obj, "coordinator_profile"):
                inlines.append(CoordinatorProfileInline(self.model, self.admin_site))

        return inlines
