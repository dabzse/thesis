from django.test import TestCase
from django.urls import reverse
from django.core.exceptions import ValidationError
from accounts.models import User, UserType, StudyMode, DegreeLevel, StudyProgram, PostalCode, StudentProfile, CompanyProfile
from .models import JobOffer, Application

class ApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Alap adattípusok
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.study_mode, _ = StudyMode.objects.get_or_create(name="Nappali")
        cls.degree_level, _ = DegreeLevel.objects.get_or_create(name="BSc")
        cls.study_program, _ = StudyProgram.objects.get_or_create(name="PTI")

        postal = PostalCode.objects.first()

        # Céges felépítés
        cls.company_user = User.objects.create_user(
            username="company_user",
            email="company@edujobs.uni",
            password="testpassword",
            user_type=cls.company_type
        )

        cls.company_profile = CompanyProfile.objects.create(
            user=cls.company_user,
            company_name="Test Company",
            postal_code=postal
        )

        # Hirdetés
        cls.job_offer = JobOffer.objects.create(
            company=cls.company_profile,
            title="Szoftverfejlesztő Gyakornok",
            description="Teszt leírás",
            is_active=True
        )

        # Diák felépítés
        cls.student_user = User.objects.create_user(
            username="studnt",
            email="studnt@std.edujobs.uni",
            password="testpassword",
            user_type=cls.student_type
        )

        cls.student_profile = StudentProfile.objects.create(
            user=cls.student_user,
            study_mode=cls.study_mode,
            degree_level=cls.degree_level,
            study_program=cls.study_program,
            postal_code=postal
        )

    def test_application_creation(self):
        """Teszteli, hogy egy diák sikeresen tud jelentkezni egy hirdetésre."""
        self.client.force_login(self.student_user)
        response = self.client.post(reverse('internships:apply_for_job', kwargs={'pk': self.job_offer.pk}))

        self.assertEqual(response.status_code, 302)  # Redirect profile or back
        self.assertEqual(Application.objects.count(), 1)
        self.assertEqual(Application.objects.first().student, self.student_profile)

    def test_application_unique_constraint(self):
        """Teszteli, hogy ugyanaz a diák nem jelentkezhet kétszer ugyanarra a hirdetésre."""
        Application.objects.create(student=self.student_profile, job_offer=self.job_offer)

        with self.assertRaisesMessage(ValidationError, "Már létezik Application ilyennel"):
            Application.objects.create(student=self.student_profile, job_offer=self.job_offer)

    def test_application_rejection_reason_validation(self):
        """Teszteli, hogy az elutasított státusz mellé kötelező-e az indoklás."""
        app = Application(
            student=self.student_profile,
            job_offer=self.job_offer,
            status=Application.StatusChoices.REJECTED,
            rejection_reason=""
        )

        with self.assertRaisesMessage(ValidationError, "Elutasítás"):
            app.clean()
