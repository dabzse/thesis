from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import (
    CompanyProfile,
    DegreeLevel,
    PostalCode,
    StudentProfile,
    StudyMode,
    StudyProgram,
    User,
    UserType,
)

from .models import Application, InternshipLog, JobOffer


class ApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Alap adattípusok
        # Default datatypes
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.study_mode, _ = StudyMode.objects.get_or_create(name="Nappali")
        cls.degree_level, _ = DegreeLevel.objects.get_or_create(name="BSc")
        cls.study_program, _ = StudyProgram.objects.get_or_create(name="PTI")

        postal = PostalCode.objects.first()

        # Cég
        # Company
        cls.company_user = User.objects.create_user(
            username="company_user", email="company@edujobs.uni", password="testpassword", user_type=cls.company_type
        )

        cls.company_profile = CompanyProfile.objects.create(
            user=cls.company_user, company_name="Test Company", postal_code=postal
        )

        # Szakmai gyakorlati lehetőségek
        # Internship offers
        cls.job_offer = JobOffer.objects.create(
            company=cls.company_profile, title="Szoftverfejlesztő Gyakornok", description="Teszt leírás", is_active=True
        )

        # Diák
        # Student
        cls.student_user = User.objects.create_user(
            username="studnt", email="studnt@std.edujobs.uni", password="testpassword", user_type=cls.student_type
        )

        cls.student_profile = StudentProfile.objects.create(
            user=cls.student_user,
            study_mode=cls.study_mode,
            degree_level=cls.degree_level,
            study_program=cls.study_program,
            postal_code=postal,
        )

    def test_application_creation(self):
        """
        hu: Teszteli, hogy egy diák sikeresen tud jelentkezni egy hirdetésre.
        en: Tests that a student can successfully apply for a job offer.
        """
        self.client.force_login(self.student_user)
        response = self.client.post(reverse("internships:apply_for_job", kwargs={"pk": self.job_offer.pk}))

        self.assertEqual(response.status_code, 302)  # Redirect profile or back
        self.assertEqual(Application.objects.count(), 1)
        self.assertEqual(Application.objects.first().student, self.student_profile)

    def test_application_unique_constraint(self):
        """
        hu: Teszteli, hogy ugyanaz a diák nem jelentkezhet kétszer ugyanarra a hirdetésre.
        en: Tests that the same student cannot apply twice for the same job offer.
        """
        Application.objects.create(student=self.student_profile, job_offer=self.job_offer)

        with self.assertRaisesMessage(ValidationError, "Már létezik Application ilyennel"):
            Application.objects.create(student=self.student_profile, job_offer=self.job_offer)

    def test_application_rejection_reason_validation(self):
        """
        hu: Teszteli, hogy az elutasított státusz mellé kötelező-e az indoklás.
        en: Tests whether a rejection reason is required along with a rejected status.
        """
        app = Application(
            student=self.student_profile,
            job_offer=self.job_offer,
            status=Application.StatusChoices.REJECTED,
            rejection_reason="",
        )

        with self.assertRaisesMessage(ValidationError, "Elutasítás"):
            app.clean()


class JobOfferSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.study_mode, _ = StudyMode.objects.get_or_create(name="Nappali")
        cls.degree_level, _ = DegreeLevel.objects.get_or_create(name="BSc")
        cls.study_program, _ = StudyProgram.objects.get_or_create(name="Programtervező informatikus")

        postal = PostalCode.objects.first()

        cls.company_user = User.objects.create_user(
            username="search_comp", email="s@c.com", password="pw", user_type=cls.company_type
        )

        cls.company_profile = CompanyProfile.objects.create(
            user=cls.company_user, company_name="Search Co", postal_code=postal
        )

        cls.student_user = User.objects.create_user(
            username="studn1", email="st@s.com", password="pw", user_type=cls.student_type
        )

        cls.student_profile = StudentProfile.objects.create(
            user=cls.student_user,
            study_mode=cls.study_mode,
            degree_level=cls.degree_level,
            study_program=cls.study_program,
            postal_code=postal,
        )

        cls.job1 = JobOffer.objects.create(
            company=cls.company_profile,
            title="Python Fejlesztő",
            description="Django backend meló",
            is_active=True,
            is_approved=True,
        )

        cls.job2 = JobOffer.objects.create(
            company=cls.company_profile,
            title="Frontend Dev",
            description="React és Vue ismeret",
            is_active=True,
            is_approved=True,
        )

        cls.job_inactive = JobOffer.objects.create(
            company=cls.company_profile,
            title="Zárt pozíció",
            description="Már nem aktuális",
            is_active=False,
            is_approved=True,
        )

    def test_job_browse_only_shows_active(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse("internships:joboffer_browse"))
        self.assertEqual(response.status_code, 200)
        jobs = response.context["job_offers"]
        self.assertEqual(len(jobs), 2)
        self.assertNotIn(self.job_inactive, jobs)

    def test_job_search_by_title(self):
        self.client.force_login(self.student_user)
        # "Python" csak a job1-ben van a címben
        # "Python" only exists in the title of the job1
        response = self.client.get(reverse("internships:joboffer_browse"), {"q": "Python"})
        jobs = response.context["job_offers"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0], self.job1)

    def test_job_search_by_description(self):
        self.client.force_login(self.student_user)
        # "Vue" csak a job2-ben van a leírásban
        # "Vue" only exists in the descripion of the job2
        response = self.client.get(reverse("internships:joboffer_browse"), {"q": "Vue"})
        jobs = response.context["job_offers"]
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0], self.job2)


class StudentProfileHoursTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.study_mode, _ = StudyMode.objects.get_or_create(name="Nappali")
        # Degree level sets required_internship_hours (FOSZ=320, else 160)
        cls.degree_level, _ = DegreeLevel.objects.get_or_create(name="BSc")
        cls.study_program, _ = StudyProgram.objects.get_or_create(name="PTI")

        postal = PostalCode.objects.first()

        cls.company_user = User.objects.create_user(
            username="company_user_hours",
            email="co_hours@edujobs.uni",
            password="testpassword",
            user_type=cls.company_type,
        )
        cls.company_profile = CompanyProfile.objects.create(
            user=cls.company_user, company_name="Test Company", postal_code=postal
        )

        cls.job_offer = JobOffer.objects.create(
            company=cls.company_profile, title="Hours Test Job", description="Teszt", is_active=True
        )

        cls.student_user = User.objects.create_user(
            username="STUHR1", email="st_hours@std.edujobs.uni", password="testpassword", user_type=cls.student_type
        )
        cls.student_profile = StudentProfile.objects.create(
            user=cls.student_user,
            study_mode=cls.study_mode,
            degree_level=cls.degree_level,
            study_program=cls.study_program,
            postal_code=postal,
        )

        # Beállítunk egy elfogadott jelentkezést
        # Setup Accepted Application
        cls.application = Application.objects.create(
            student=cls.student_profile, job_offer=cls.job_offer, status=Application.StatusChoices.ACCEPTED
        )

    def test_total_verified_hours_calculation(self):
        """
        hu: Teszteli a hitelesített órák összesítését
            (csak a munkáltató által jóváhagyott naplók alapján)
            és a hiányzó órák számítását.
        en: Tests the calculation of total verified hours
            (only counting logs verified by the employer)
            and the remaining missing hours.
        """
        # Kezdetben 0 óra
        # Initially 0 hours
        self.assertEqual(self.student_profile.total_verified_hours, 0)
        self.assertEqual(self.student_profile.missing_hours, 160)

        # Hozzáadunk 8 órát, amit a diák írt, de a cég még nem vett át
        # Add 8 hours that the student wrote, but the company has not yet accepted
        InternshipLog.objects.create(
            application=self.application,
            date=date.today(),
            hours_worked=8,
            description="Tesztmunka",
            employer_signed=False,
        )
        self.assertEqual(self.student_profile.total_verified_hours, 0)

        # Hozzáadunk újabb 8 órát, amit a cég már aláírt
        # Add another 8 hours that the company has already signed
        InternshipLog.objects.create(
            application=self.application,
            date=date(2025, 1, 1),
            hours_worked=8,
            description="Hitelesített",
            employer_signed=True,
        )
        self.assertEqual(self.student_profile.total_verified_hours, 8)
        self.assertEqual(self.student_profile.missing_hours, 152)

    def test_missing_hours_no_negative(self):
        """(missing_hours)
        hu: Biztosítja, hogy a hátralévő kötelező órák száma ne mehessen nulla alá,
            még akkor sem, ha a hallgató túlteljesítette azt.
        en: Ensures that the remaining required hours cannot go below zero
            even if the student has exceeded it.
        """
        # Hozzáadunk 200 órát
        # Add 200 hours
        for i in range(25):
            InternshipLog.objects.create(
                application=self.application,
                date=date(2025, 2, i + 1),
                hours_worked=8,
                description=f"Day {i}",
                employer_signed=True,
            )

        self.assertEqual(self.student_profile.total_verified_hours, 200)
        self.assertEqual(self.student_profile.missing_hours, 0)  # Ne legyen negatív  # Should not be negative
