from django.core.exceptions import ValidationError
from django.test import TestCase

from accounts.models import User, UserType


class UserValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # A teszteléshez szükséges felhasználótípusok létrehozása
        # Create necessary UserTypes for testing
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.coordinator_type, _ = UserType.objects.get_or_create(code="coordinator", defaults={"name": "Koordinátor"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})
        cls.admin_type, _ = UserType.objects.get_or_create(code="admin", defaults={"name": "Adminisztrátor"})

    def test_student_neptun_valid(self):
        """
            hu: Teszteli, hogy egy érvényes diák Neptun kód (6 karakter, első betű, többi alfanumerikus)
                sikeresen átmegy-e a validáción és elmentésre kerül.
            en: Tests that a valid student Neptun code (6 characters, first letter, rest alphanumeric)
                successfully passes validation and gets saved.
        """
        user = User(username="zklstp", email="zklstp@std.edujobs.uni", password="testpass", user_type=self.student_type)
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "zklstp")

    def test_student_neptun_lowercase_conversion(self):
        """
            hu: Teszteli, hogy a megadott diák Neptun kód automatikusan kisbetűssé konvertálódik-e mentés előtt.
            en: Tests that the provided student Neptun code is automatically converted to lowercase before saving.
        """
        user = User(
            username="ZKLsTP", email="zklstp2@std.edujobs.uni", password="testpass", user_type=self.student_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "zklstp")  # Should be cast to lowercase  # Kisbetűssé alakítja át

    def test_student_neptun_invalid_length(self):
        """
        HU:
            Teszteli, hogy a diák Neptun kód pontosan 6 karakter hosszú-e.
            Ellenőrzi a túl rövid és túl hosszú bemeneteket is, melyek ValidationError-t kell dobjanak.
        EN:
            Tests that the student Neptun code is exactly 6 characters long.
            Checks both too short and too long inputs, which should raise a ValidationError.
        """
        user = User(
            username="zklst",  # Too short (5 chars)  # Túl rövid (5 karakter)
            email="short@std.edujobs.uni",
            password="testpass",
            user_type=self.student_type,
        )
        with self.assertRaises(ValidationError):
            user.full_clean()

        user2 = User(
            username="zklstp0",  # Too long (7 chars)  # Túl hosszú (7 karakter)
            email="long@std.edujobs.uni",
            password="testpass",
            user_type=self.student_type,
        )
        with self.assertRaises(ValidationError):
            user2.full_clean()

    def test_student_neptun_invalid_start(self):
        """
        HU:
            Teszteli, hogy a diák Neptun kód muszáj betűvel kezdődjön.
            Ha számmal kezdődik, ValidationError-t kell dobnia.
        EN:
            Tests that the student Neptun code must start with a letter.
            If it starts with a number, it should raise a ValidationError.
        """
        user = User(
            username="0klstp",  # Starts with number  # Számmal kezdődik
            email="num@std.edujobs.uni",
            password="testpass",
            user_type=self.student_type,
        )
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_coordinator_neptun_valid(self):
        """
        hu: Teszteli, hogy egy érvényes koordinátor azonosító (pontosan 6 karakter hosszan)
            sikeresen átmegy-e a validáción.
        en: Tests that a valid coordinator ID (exactly 6 characters in length)
            successfully passes validation.
        """
        user = User(username="coord1", email="coord1@edujobs.uni", password="testpass", user_type=self.coordinator_type)
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "coord1")

    def test_company_username_no_length_restriction(self):
        """
        HU:
            Teszteli, hogy a cég (company) típusú felhasználónevekre nem vonatkoznak a diákokra és
            koordinátorokra érvényes hosszkötöttségi (Neptun szerű) szabályok.
        EN:
            Tests that company type usernames are not subject to the length restriction rules
            (Neptun-like) applicable to students and coordinators.
        """
        user = User(
            username="company_with_long_name_123",
            email="longcompany@edujobs.uni",
            password="testpass",
            user_type=self.company_type,
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "company_with_long_name_123")

    def test_admin_username_no_length_restriction(self):
        """
        HU:
            Teszteli, hogy az admin (Adminisztrátor) típusú felhasználónevekre nem vonatkoznak a
            6 karakteres hosszkötöttségi szabályok, sikeresen menthető bármilyen névvel (pl. admin0).
        EN:
            Tests that admin type usernames are not subject to the 6-character length restriction rules,
            and can be successfully saved with any name (e.g., admin0).
        """
        user = User(username="admin0", email="admin0@edujobs.uni", password="testpass", user_type=self.admin_type)
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "admin0")


class ProfileUpdateViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Alapfelhasználók létrehozása a nézetek teszteléséhez
        # Setting up basic users for testing the views
        cls.student_type, _ = UserType.objects.get_or_create(code="student", defaults={"name": "Hallgató"})
        cls.company_type, _ = UserType.objects.get_or_create(code="company", defaults={"name": "Cég"})

        cls.student_user = User.objects.create_user(
            username="studnt", email="studnt@std.edujobs.uni", password="testpassword", user_type=cls.student_type
        )

        cls.company_user = User.objects.create_user(
            username="company_user", email="company@edujobs.uni", password="testpassword", user_type=cls.company_type
        )

    def test_student_profile_update_view_auth(self):
        """
            hu: Teszteli, hogy bejelentkezés nélkül átirányít-e a student_profile_edit nézet.
            en: Tests that without logging in, it redirects to the student_profile_edit view.
        """
        response = self.client.get("/accounts/profile/student/update/")
        self.assertEqual(response.status_code, 302)  # Redirects to login  # Belépésre irányít

    def test_company_profile_update_view_auth(self):
        """
            hu: Teszteli, hogy bejelentkezés nélkül átirányít-e a company_profile_edit nézet.
            en: Tests that without logging in, it redirects to the company_profile_edit view.
        """
        response = self.client.get("/accounts/profile/company/update/")
        self.assertEqual(response.status_code, 302)  # Redirects to login  # Belépésre irányít
