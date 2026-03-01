from django.test import TestCase
from django.core.exceptions import ValidationError
from accounts.models import User, UserType

class UserValidationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Create necessary UserTypes for testing
        cls.student_type = UserType.objects.create(code="student", name="Hallgató")
        cls.coordinator_type = UserType.objects.create(code="coordinator", name="Koordinátor")
        cls.company_type = UserType.objects.create(code="company", name="Cég")
        cls.admin_type = UserType.objects.create(code="admin", name="Adminisztrátor")

    def test_student_neptun_valid(self):
        """
        Teszteli, hogy egy érvényes diák Neptun kód (6 karakter, első betű, többi alfanumerikus) sikeresen átmegy-e a validáción és elmentésre kerül.
        """
        user = User(
            username="zklstp",
            email="zklstp@std.edujobs.uni",
            user_type=self.student_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "zklstp")

    def test_student_neptun_lowercase_conversion(self):
        """
        Teszteli, hogy a megadott diák Neptun kód automatikusan kisbetűssé konvertálódik-e mentés előtt.
        """
        user = User(
            username="ZKLsTP",
            email="zklstp2@std.edujobs.uni",
            user_type=self.student_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "zklstp")  # Should be cast to lowercase

    def test_student_neptun_invalid_length(self):
        """
        Teszteli, hogy a diák Neptun kód pontosan 6 karakter hosszú-e.
        Ellenőrzi a túl rövid és túl hosszú bemeneteket is, melyek ValidationError-t kell dobjanak.
        """
        user = User(
            username="zklst",  # Too short (5 chars)
            email="short@std.edujobs.uni",
            user_type=self.student_type
        )
        with self.assertRaises(ValidationError):
            user.full_clean()

        user2 = User(
            username="zklstp0",  # Too long (7 chars)
            email="long@std.edujobs.uni",
            user_type=self.student_type
        )
        with self.assertRaises(ValidationError):
            user2.full_clean()

    def test_student_neptun_invalid_start(self):
        """
        Teszteli, hogy a diák Neptun kód muszáj betűvel kezdődjön.
        Ha számmal kezdődik, ValidationError-t kell dobnia.
        """
        user = User(
            username="0klstp",  # Starts with number
            email="num@std.edujobs.uni",
            user_type=self.student_type
        )
        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_coordinator_neptun_valid(self):
        """
        Teszteli, hogy egy érvényes koordinátor azonosító (pontosan 6 karakter hosszan)
        sikeresen átmegy-e a validáción.
        """
        user = User(
            username="coord1",
            email="coord1@edujobs.uni",
            user_type=self.coordinator_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "coord1")

    def test_company_username_no_length_restriction(self):
        """
        Teszteli, hogy a cég (company) típusú felhasználónevekre nem vonatkoznak
        a diákokra és koordinátorokra érvényes hosszkötöttségi (Neptun szerű) szabályok.
        """
        user = User(
            username="company_with_long_name_123",
            email="longcompany@edujobs.uni",
            user_type=self.company_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "company_with_long_name_123")

    def test_admin_username_no_length_restriction(self):
        """
        Teszteli, hogy az admin (Adminisztrátor) típusú felhasználónevekre nem vonatkoznak a 6 karakteres hosszkötöttségi szabályok, sikeresen menthető bármilyen névvel (pl. admin0).
        """
        user = User(
            username="admin0",
            email="admin0@edujobs.uni",
            user_type=self.admin_type
        )
        user.full_clean()
        user.save()
        self.assertEqual(user.username, "admin0")
