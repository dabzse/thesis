import random
from datetime import timedelta

from django.utils import timezone

JOB_TITLES_IT = [
    "PHP 8.5 backend és Vue 3 frontend fejlesztő gyakornok",
    "PHP 8.5 / Laravel fejlesztő gyakornok OOP szemlélettel",
    "Python backend fejlesztő gyakornok",
    "Frontend fejlesztő (Vue/Svelte/React) gyakornok",
    "Node.js, TypeScript fullstack fejlesztő gyakornok",
    "Junior java fejlesztő",
    "DevOps mérnök gyakornok",
    "Szoftvertesztelő (QA) gyakornok",
    "Adatmérnök (Data Engineer) gyakornok",
    "Kiberbiztonsági elemző",
    "C++ fejlesztő gyakornok",
    "C# / .NET junior fejlesztő",
    "Rendszergazda gyakornok",
]

JOB_TITLES_EDU = [
    "Általános iskolai tanító (alsó tagozat)",
    "Matematika-Informatika szakos tanár",
    "Gyógypedagógus gyakornok",
    "Óvodapedagógus végzős hallgatóknak",
    "Angol szakos tanársegéd (részmunkaidő)",
]

JOB_DESCRIPTIONS_IT = [
    (
        "Csatlakozz dinamikusan fejlődő csapatunkhoz! Fő feladatod a mikroszolgáltatások fejlesztése és "
        "karbantartása lesz. Agilis környezetben dolgozunk, modern technológiákkal. Amit kínálunk: mentorálás, "
        "rugalmas munkaidő, home office lehetőség. FIZETETT GYAKORNOKI POZÍCIÓ: Bruttó 2000 Ft/óra."
    ),
    (
        "Lelkes hallgatók jelentkezését várjuk, akik vonzódnak a webes technológiákhoz. A fő feladatod API "
        "integrációk fejlesztése (AI/LLM irányon), továbbá a meglévő rendszereink optimalizálása, valamint "
        "új funkciók fejlesztése lesz tapasztalt mérnökök iránymutatásával. Amit adunk: Bruttó 1850 Ft/óra "
        "bérezés és heti 1 ingyenes pizzanap a csapatépítés jegyében. Jelenleg 2 szabad helyünk van!"
    ),
    (
        "Gyere és dolgozz velünk a legújabb cloud megoldásokon (AWS/Azure/GCP). Ha érdekel a CI/CD, "
        "a konténerizáció (Docker, Kubernetes) és az automatizálás, itt a helyed! Bérezés megegyezés szerint, "
        "gyakornoki programunk végén akár főállású ajánlatot is adhatunk."
    ),
    (
        "Tesztelési folyamatok automatizálásában és manuális tesztek futtatásában számítunk a segítségedre. "
        "Megtanulhatod a legelterjedtebb tesztelési keretrendszerek (pl. Selenium, Cypress) használatát "
        "valós projekteken. Juttatás: alapbér + SZÉP kártya juttatás."
    ),
    (
        "Adatalapú döntéshozatal támogatására keresünk gyakornokot. Adatbázisok tervezése, adatkinyerés, "
        "tisztítás és vizualizáció (SQL, Python, PowerBI) lesz a fő csapásirány. Heti minimum 20 óra "
        "vállalása szükséges bruttó 2200 Ft/óra bér mellett."
    ),
]

JOB_DESCRIPTIONS_EDU = [
    (
        "Vidám, befogadó tantestületünkbe keresünk lelkes alsó tagozatos tanítót vagy végzős hallgatót "
        "szakmai gyakorlatra. Mentortanárt és támogató közösséget biztosítunk az intézményünkben. "
        "Lehetőség van a gyakorlat utáni véglegesítésre is."
    ),
    (
        "Óvodapedagógus hallgatókat várunk szeretettel szakmai gyakorlatra! Nálunk megismerkedhetsz a vegyes "
        "csoportok sajátosságaival, és kipróbálhatod a legújabb játékos fejlesztési módszereket. "
        "A gyakorlat idejére ösztöndíjat biztosítunk."
    ),
    (
        "Bővítjük csapatunkat! Olyan gyógypedagógus gyakornokot keresünk, aki elhivatott a sajátos nevelési "
        "igényű gyermekek fejlesztése iránt. Szakmai fejlődésedet tapasztalt gyógypedagógusaink támogatják. "
        "Kiemelt gyakornoki bérezés (Bruttó 2500 Ft/óra)."
    ),
    (
        "Középiskolánk matematika-informatika szakos tanár/tanárjelölt kollégát keres heti 15 órában. "
        "Modern informatikai felszereltséggel (okostáblák, jól felszerelt géptermek) és jófej diákokkal várunk. "
        "Bér: megállapodás szerint."
    ),
]


def _create_edujobs_offer(company_profile_model, job_offer_model, postal_codes, now, coordinators):
    companies = list(company_profile_model.objects.all())
    edujobs_company = next((c for c in companies if c.user.username == "edujobs"), None)
    if not edujobs_company:
        return

    job = job_offer_model.objects.create(
        company=edujobs_company,
        title="Edu_Jobs platform fejlesztő gyakornok (Python/Django)",
        description=(
            "KIEMELT LEHETŐSÉG! Várunk az Edu_Jobs csapatába! Fő feladatod a platform fejlesztése és "
            "karbantartása lesz (Python/Django). Agilis környezet, modern technológiák. Amire mindenképpen "
            "szükséged van: VSCodium, Fedora GNU/Linux vagy Arch Linux vagy Debian GNU/Linux, Git és "
            "PostgreSQL ismerete. Amit kínálunk: mentorálás, rugalmas munkaidő, home office lehetőség. "
            "FIZETETT GYAKORNOKI POZÍCIÓ: Bruttó 3000 Ft/óra."
        ),
        postal_code=edujobs_company.postal_code if edujobs_company.postal_code else random.choice(postal_codes),
        is_active=True,
        is_approved=True,
        approved_by=random.choice(coordinators) if coordinators else None,
        available_positions=3,
    )

    random_days = random.randint(0, 5)
    job.created_at = now - timedelta(days=random_days, hours=random.randint(0, 23))
    job.save()


def _create_random_job(job_offer_model, company, postal_codes, now, coordinators):
    is_it_category = random.choice([True, False])

    if is_it_category:
        title = random.choice(JOB_TITLES_IT)
        description = random.choice(JOB_DESCRIPTIONS_IT)
    else:
        title = random.choice(JOB_TITLES_EDU)
        description = random.choice(JOB_DESCRIPTIONS_EDU)

    if random.random() < 0.8 and company.postal_code:
        job_postal_code = company.postal_code
    else:
        job_postal_code = random.choice(postal_codes)

    available_positions = 1
    if title == "PHP 8.5 backend és Vue 3 frontend fejlesztő gyakornok" and company.user.username == "taipofmv":
        available_positions = 2
    else:
        available_positions = random.randint(1, 5)

    job = job_offer_model.objects.create(
        company=company,
        title=title,
        description=description,
        postal_code=job_postal_code,
        is_active=True,
        is_approved=True,
        approved_by=random.choice(coordinators) if coordinators else None,
        available_positions=available_positions,
    )

    random_days = random.randint(0, 30)
    random_hours = random.randint(0, 23)
    random_minutes = random.randint(0, 59)
    job.created_at = now - timedelta(days=random_days, hours=random_hours, minutes=random_minutes)
    job.save()


def generate_fake_job_offers(company_profile_model, job_offer_model, postal_code_model, coordinators_qs, count=15):
    """
    Random álláshirdetéseket generál a megadott cégekhez.
    """
    random.seed(24413)  # determinisztikus

    companies = list(company_profile_model.objects.all())
    postal_codes = list(postal_code_model.objects.exclude(code="1187"))
    coordinators = list(coordinators_qs)

    if not companies or not postal_codes:
        return

    now = timezone.now()

    # 1. Speciális Edu_Jobs pozíció generálása KIZÁRÓLAG EGYSZER
    _create_edujobs_offer(company_profile_model, job_offer_model, postal_codes, now, coordinators)

    # 2. Generáljuk a többit
    other_companies = [c for c in companies if c.user.username != "edujobs"]
    if not other_companies:
        return

    for _ in range(count - 1):  # -1 mert az Edu_Jobs egyet már elvett
        company = random.choice(other_companies)
        _create_random_job(job_offer_model, company, postal_codes, now, coordinators)
