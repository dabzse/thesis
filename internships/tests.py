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

class JobOfferSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.study_mode, _ = StudyMode.objects.get_or_create(name="Nappali")
        cls.degree_level, _ = DegreeLevel.objects.get_or_create(name="BSc")
        cls.study_program, _ = StudyProgram.objects.get_or_create(name="PTI")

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
            user=cls.student_user, study_mode=cls.study_mode, degree_level=cls.degree_level,
            study_program=cls.study_program, postal_code=postal
        )

        cls.job1 = JobOffer.objects.create(
            company=cls.company_profile, title="Python Fejlesztő", description="Django backend meló", is_active=True
        )

        cls.job2 = JobOffer.objects.create(
            company=cls.company_profile, title="Frontend Dev", description="React és Vue ismeret", is_active=True
        )

        cls.job_inactive = JobOffer.objects.create(
            company=cls.company_profile, title="Zárt pozíció", description="Már nem aktuális", is_active=False
        )

    def test_job_browse_only_shows_active(self):
        self.client.force_login(self.student_user)
        response = self.client.get(reverse('internships:joboffer_browse'))
        self.assertEqual(response.status_code, 200)
        jobs = response.context['job_offers']
        self.assertEqual(len(jobs), 2)
        self.assertNotIn(self.job_inactive, jobs)

    def test_job_search_by_title(self):
        self.client.force_login(self.student_user)
        # "Python" csak a job1-ben van a címben
        response = self.client.get(reverse('internships:joboffer_browse'), {'q': 'Python'})
        jobs = response.context['job_offers']
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0], self.job1)

    def test_job_search_by_description(self):
        self.client.force_login(self.student_user)
        # "Vue" csak a job2-ben van a leírásban
        response = self.client.get(reverse('internships:joboffer_browse'), {'q': 'Vue'})
        jobs = response.context['job_offers']
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0], self.job2)
