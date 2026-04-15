from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

# Create your models here.


NEPTUN_REGEX_MESSAGE = (
    "A hallgatói/tanári felhasználónév pontosan 6 karakter hosszú,\n"
    "betűvel kezdődik, és utána csak betűket illetve számokat tartalmazhat,\n"
    "(Neptun kód)."
)

NEPTUN_REGEX = RegexValidator(
    regex=r"^[a-z][a-z0-9]{5}$",
    message=NEPTUN_REGEX_MESSAGE,
)

# --- felhasználói szerepkörök ---


class UserType(models.Model):
    """
    Felhasználói szerepkörök (kapcsolótábla)
    """

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=50)

    def __str__(self):
        return str(self.name)


# --- felhasználói alapmodell ---


class User(AbstractUser):
    """
    Egyedi felhasználói modell.
    Soft delete elvet alkalmazunk, az adatbázisból nem törlünk.

    Felhasználónév szabály:
        - student:
            - pontosan 6 karakter,
            - betűvel kezdődik,
            - utána csak A-Z0-9 (Neptun kód)
        - coordinator:
            - szintén Neptun jellegű, de nincs std. domain
        - company:
            - nincs korlátozás a felhasználónévre
    """

    username = models.CharField(
        max_length=150,  # cég miatt hosszabb
        unique=True,
        blank=False,
    )

    def clean(self):
        super().clean()

        # case-insensitive kezelés
        self.username = self.username.lower()

        # csak student és coordinator esetén Neptun-szabály
        if self.user_type.code in ("student", "coordinator"):
            NEPTUN_REGEX(self.username)

    def save(self, *args, **kwargs):
        # biztosítjuk, hogy mentés előtt is lefusson
        self.full_clean()
        super().save(*args, **kwargs)

    email = models.EmailField(unique=True, blank=False)

    user_type = models.ForeignKey(
        UserType,
        on_delete=models.PROTECT,
        related_name="users",
    )

    # általános, minden felhasználóra érvényes extra mezők
    phone_number = models.CharField(max_length=30, blank=True)

    # soft delete: adatbázisból soha nem törlünk
    is_deleted = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.username} ({self.user_type})"


# --- tanulmányi kapcsolótáblák ---


class StudyMode(models.Model):
    """
    nappali / levelező / távoktatás
    """

    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return str(self.name)


class DegreeLevel(models.Model):
    """
    FOSZ / BA / BSc / MSc / PhD
    """

    name = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return str(self.name)


class StudyProgram(models.Model):
    """
    programtervező informatikus [fejlesztő],
    programtervező matematikus,
    mérnök informatikus,
    gazdaságinformatikus,
    informatikatanár,
    gépészmérnök,
    villamosmérnök,
    gyógypedagógus,
    csecsemőgondozó,
    logopédus,
    szurdopedagógus,
    stb.
    """

    name = models.CharField(max_length=150, unique=True)

    def __str__(self):
        return str(self.name)


# --- földrajzi adatok ---


class Country(models.Model):
    """
    Országok törzsadat.
    Csak azt jelöljük, hogy jelenleg létezik-e.
    Gyakorlati hely csak létező országban értelmezett.
    Egyik napról a másikra széthullhat egy ország (pl. Jugoszlávia),
    vagy új ország jöhet létre (pl. Dél-Szudán),
    esetleg megváltozhat az országkód (pl. Montenegró),
    vagypedig egy ország egy másikhoz csatlakozik (pl. Kelet-Németország),
    netán névváltozás történik (pl. Burma -> Myanmar),
    de előfordulhat, hogy egy ország megszűnik létezni (pl. Csehszlovákia).
    """

    code = models.CharField(
        max_length=2,
        unique=True,
        help_text="ISO 3166-1 alpha-2 országkód (pl. HU, GB, AU, NZ)",
    )
    name = models.CharField(max_length=100, unique=True)
    is_still_exists = models.BooleanField(default=True)

    def __str__(self):
        return str(self.name)


class Region(models.Model):
    """
    Régió / tartomány / megye / állam jellegű egység.
    Országon belüli közigazgatási felosztás.
    """

    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="regions",
    )
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = ("country", "name")

    def __str__(self):
        return f"{self.name} ({self.country.code})"


class City(models.Model):
    """
    Település.
    Nem tartalmaz irányítószámot, mert az országonként
    eltérő struktúrájú lehet.
    # leghosszabb városnév: 58 karakter (Wales)
    # leghosszabb településnév: 169 karakter, szóközök nélkül (Thaiföld, Bangkok)
    # leghosszabb domb: 305 m magas, 85 karakter (NZ)
    MAGYAR leghosszabb településnév, 20 karakter: Jászfelsőszentgyörgy
    """

    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="cities",
    )
    region = models.ForeignKey(
        Region,
        on_delete=models.PROTECT,
        related_name="cities",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=100)

    class Meta:
        unique_together = ("country", "name")

    def __str__(self):
        return f"{self.name}, {self.country.code}"


class PostalCode(models.Model):
    """
    Irányítószám külön táblában.
    Így kezelhető:
        - több irsz. egy városhoz
        - azonos irsz. több településhez (ritka, de létezik)
    MAGYAR irányítószám: 4 számjegy
    BRIT irányítószám: ME14 2TA, NW11 9ET (ezeken laktam)
    """

    city = models.ForeignKey(
        City,
        on_delete=models.PROTECT,
        related_name="postal_codes",
    )
    code = models.CharField(
        max_length=10,
        db_index=True,
    )

    class Meta:
        unique_together = ("city", "code")

    def __str__(self):
        return f"{self.code} {self.city.name}"


# --- profilok ---


class StudentProfile(models.Model):
    """
    Hallgatói profil.
    A User-hez One-To-One kapcsolatban áll.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="student_profile",
    )

    study_mode = models.ForeignKey(StudyMode, on_delete=models.PROTECT)
    degree_level = models.ForeignKey(DegreeLevel, on_delete=models.PROTECT)
    study_program = models.ForeignKey(StudyProgram, on_delete=models.PROTECT)
    graduation_year = models.PositiveIntegerField(null=True, blank=True)
    bio = models.TextField(blank=True)
    postal_code = models.ForeignKey(PostalCode, on_delete=models.PROTECT, null=True, blank=True)
    cv_file = models.FileField(upload_to="cvs/", blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def required_internship_hours(self):
        if self.degree_level and self.degree_level.name == "FOSZ":
            return 320
        return 160

    @property
    def total_verified_hours(self):
        total = 0
        accepted_apps = self.applications.filter(status="accepted")
        for app in accepted_apps:
            total += app.total_verified_hours
        return total

    @property
    def missing_hours(self):
        diff = self.required_internship_hours - self.total_verified_hours
        return diff if diff > 0 else 0

    @property
    def has_accepted_application(self):
        """
        HU: Van-e a hallgatónak bármilyen elfogadott jelentkezése (akár lezárt is).
        EN: Does the student have any accepted application (even closed ones).
        """
        from internships.models import Semester

        current_semester = Semester.objects.filter(is_current=True).first()
        if current_semester:
            return self.applications.filter(semester=current_semester, status="accepted").exists()
        return self.applications.filter(status="accepted").exists()

    @property
    def has_active_internship(self):
        """
        HU: Van-e a hallgatónak olyan elfogadott gyakorlata, ami még nem zárult le
            (se koordinátori elismeréssel, se a hitelesített óraszám elérésével).
        EN: Does the student have an accepted internship that has not yet been closed
            (neither by coordinator recognition nor by reaching the verified number of hours).
        """
        # Megnézzük az összes elfogadott jelentkezést
        # Let's check all accepted applications
        accepted_apps = self.applications.filter(status="accepted")
        for app in accepted_apps:
            if not app.is_completed:
                return True
        return False

    @property
    def accepted_application_id(self):
        app = self.applications.filter(status="accepted").first()
        return app.id if app else None

    def __str__(self):
        return f"Hallgató profil: {self.user.username}"


class CompanyProfile(models.Model):
    """
    Céges profil.
    Szintén One-To-One kapcsolat a User-rel.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="company_profile",
    )
    company_name = models.CharField(max_length=150)
    logo = models.ImageField(upload_to="company_logos/", blank=True, null=True)
    website = models.URLField(blank=True)
    description = models.TextField(blank=True)
    postal_code = models.ForeignKey(PostalCode, on_delete=models.PROTECT, null=True, blank=True)

    # Cég jóváhagyása koordinátor által
    is_approved = models.BooleanField(default=False, verbose_name="Koordinátor által jóváhagyva")
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_companies",
        verbose_name="Jóváhagyta",
    )
    approved_at = models.DateTimeField(null=True, blank=True, verbose_name="Jóváhagyás ideje")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return str(self.company_name)


class CoordinatorProfile(models.Model):
    """
    Koordinátori profil (pl. kari / intézményi kapcsolattartó).
    Jogosultsága tipikusan hallgatók és cégek összekapcsolása,
    gyakorlati helyek felügyelete.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="coordinator_profile",
    )
    organization = models.CharField(max_length=150)
    title = models.CharField(max_length=100, blank=True)
    delegates = models.ManyToManyField(
        "self",
        symmetrical=False,
        related_name="delegated_from",
        blank=True,
        verbose_name="Helyettesítő koordinátorok",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def get_recursive_delegates(self, visited=None):
        """
        HU: Visszaadja az összes olyan koordinátort (rekurzívan), aki helyettesítheti ezt a koordinátort.
        EN: Returns all coordinators (recursively) who can substitute this coordinator.
        """
        if visited is None:
            visited = set()
        visited.add(self.pk)
        results = set()
        for delegate in self.delegates.all():
            if delegate.pk not in visited:
                results.add(delegate)
                results.update(delegate.get_recursive_delegates(visited))
        return results

    def get_recursive_delegators(self, visited=None):
        """
        HU: Visszaadja az összes olyan koordinátort (rekurzívan), akit ez a koordinátor helyettesíthet.
        EN: Returns all coordinators (recursively) whom this coordinator can substitute.
        """
        if visited is None:
            visited = set()
        visited.add(self.pk)
        results = set()
        # delegated_from is the related_name for delegates
        for delegator in self.delegated_from.all():
            if delegator.pk not in visited:
                results.add(delegator)
                results.update(delegator.get_recursive_delegators(visited))
        return results

    def __str__(self):
        return f"Koordinátor: {self.user.username}"
