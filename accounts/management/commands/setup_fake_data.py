import os
import random

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import (
    CompanyProfile,
    CoordinatorProfile,
    DegreeLevel,
    PostalCode,
    StudentProfile,
    StudyMode,
    StudyProgram,
    User,
    UserType,
)
from FAKER_TOOLS.job_faker import generate_fake_job_offers
from FAKER_TOOLS.user_faker import sample_users
from internships.models import JobOffer

DEFAULT_ADMIN_PASSWORD = os.environ.get(
    "EDUJOBS_ADMIN_PASSWORD", "82EduJobs85"
)
DEFAULT_STUDENT_PASSWORD = os.environ.get(
    "EDUJOBS_STUDENT_PASSWORD", "82stdpasswd85"
)
DEFAULT_COORDINATOR_PASSWORD = os.environ.get(
    "EDUJOBS_COORDINATOR_PASSWORD", "82coordpasswd85"
)
DEFAULT_COMPANY_PASSWORD = os.environ.get(
    "EDUJOBS_COMPANY_PASSWORD", "82companypasswd85"
)


class Command(BaseCommand):
    help = "Seeds the database with fake data (users, profiles, lookup tables)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--clean",
            action="store_true",
            help="Wipe all existing non-system users and related data first.",
        )

    def handle(self, *args, **options):
        # HU: determinisztikus futtatás a fakerhez
        # (és majd a random.choice-hoz is a biztonság kedvéért)
        # EN: deterministic run for the faker
        # (and also for random.choice for safety)
        random.seed(24413)

        clean = options.get("clean")

        if clean:
            self.stdout.write(self.style.WARNING("Cleaning existing data..."))
            with transaction.atomic():
                StudentProfile.objects.all().delete()
                CompanyProfile.objects.all().delete()
                CoordinatorProfile.objects.all().delete()
                User.objects.filter(is_superuser=False).delete()

                # HU: nem töröljük a táblákat, mert azokat újra lehet használni
                # EN: we don't delete lookups/geodata as they can just be reused safely

        with transaction.atomic():
            self._create_lookup_data()
            self._create_admin()
            self._create_users()
            self._create_job_offers()

        self.stdout.write(self.style.SUCCESS("Fake data generation complete!"))

    def _create_job_offers(self):
        self.stdout.write("Generating sample job offers for companies...")

        # HU: Kitöröljük a régieket a biztonság kedvéért, de a clean kapcsoló is elég
        # EN: We delete the old ones for safety, but the clean switch is enough
        JobOffer.objects.all().delete()
        coordinators_qs = User.objects.filter(
            user_type__code="coordinator"
        ).order_by(
            "id"
        )
        generate_fake_job_offers(
            CompanyProfile, JobOffer, PostalCode, coordinators_qs, count=30
        )

    def _create_lookup_data(self):
        self.stdout.write("Creating lookup tables (UserType, StudyMode, etc.)...")

        # UserTypes
        for code, name in [
            ("student", "Hallgató"),
            ("coordinator", "Koordinátor"),
            ("company", "Cég"),
            ("admin", "Adminisztrátor"),
        ]:
            UserType.objects.get_or_create(code=code, defaults={"name": name})

        # StudyModes
        for name in ["nappali", "levelező", "távoktatás"]:
            StudyMode.objects.get_or_create(name=name)

        # DegreeLevels
        for name in ["FOSZ", "BA", "BSc", "MA", "MSc", "PhD"]:
            DegreeLevel.objects.get_or_create(name=name)

        # StudyPrograms
        programs = [
            "Programtervező informatikus",
            "Programtervező matematikus",
            "Mérnök informatikus",
            "Gazdaságinformatikus",
            "Informatikatanár",
            "Általános iskolai tanító",
            "Általános iskolai tanár",
            "Gyógypedagógus",
            "Óvodapedagógus",
        ]

        for name in programs:
            StudyProgram.objects.get_or_create(name=name)

    def _create_admin(self):
        self.stdout.write("Ensuring standard admin user exists...")
        admin_type, _ = UserType.objects.get_or_create(code="admin")

        # ADMIN is 6 karakter kell legyen:
        # admin[a-z0-9]{1}
        # vagy
        # [a-z0-9]{1}admin
        admin_username = "admin0"

        if not User.objects.filter(username=admin_username).exists():
            User.objects.create(
                username=admin_username,
                email=f"{admin_username}@edujobs.uni",
                is_superuser=True,
                is_staff=True,
                password=make_password(DEFAULT_ADMIN_PASSWORD),
                user_type=admin_type,
            )

    def _create_users(self):
        self.stdout.write("Generating sample users and randomized users...")

        for user_data in sample_users:
            username = user_data["username"]
            if User.objects.filter(username=username).exists():
                continue

            user_type = UserType.objects.get(code=user_data["user_type_code"])

            password = DEFAULT_STUDENT_PASSWORD

            if user_type.code == "coordinator":
                password = DEFAULT_COORDINATOR_PASSWORD

            elif user_type.code == "company":
                password = DEFAULT_COMPANY_PASSWORD

            user = User(
                username=username,
                email=user_data["email"],
                user_type=user_type,
                password=make_password(password),
                is_active=True,
            )

            # Full clean will validate the regex for student/coordinator
            user.full_clean()
            user.save()

            # Profile creation
            postal_code = None

            if "postal_code" in user_data:
                postal_code = PostalCode.objects.filter(
                    code=user_data["postal_code"]
                ).first()

            if not postal_code:
                # Random valid postal code from DB that does NOT have the '1187' code
                qs = PostalCode.objects.exclude(code="1187").order_by("?")
                postal_code = qs.first()

            if user_type.code == "student":
                StudentProfile.objects.create(
                    user=user,
                    study_mode=StudyMode.objects.get(name=user_data["study_mode_code"]),
                    degree_level=DegreeLevel.objects.get(
                        name=user_data["degree_level_name"]
                    ),
                    study_program=StudyProgram.objects.get(
                        name=user_data["study_program_name"]
                    ),
                    postal_code=postal_code,
                    graduation_year=user_data.get(
                        "graduation_year", random.randint(2026, 2030)
                    ),
                )

            elif user_type.code == "coordinator":
                CoordinatorProfile.objects.create(
                    user=user,
                    organization=user_data.get("organization", "IK"),
                    title=user_data.get("title", ""),
                )

            elif user_type.code == "company":
                CompanyProfile.objects.create(
                    user=user,
                    company_name=user_data.get("company_name", f"{username} Ltd."),
                    description=user_data.get("company_description", ""),
                    postal_code=postal_code,
                )
