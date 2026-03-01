import random
import string
from faker import Faker

fake = Faker()
fake.seed_instance(24413)  # determinisztikus generálás


COORD_ORG = "Informatikai Kar"
COORD_TITLE = "Kari koordinátor"


# Sample users lista
sample_users = [
    # Hallgatók
    {
        "username": "zklstp",
        "email": "zklstp@std.edujobs.uni",
        "user_type_code": "student",
        "study_mode_code": "levelező",
        "degree_level_name": "BSc",
        "study_program_name": "Programtervező informatikus",
        "city_name": "Budapest XV. kerület",
        "postal_code": "1152",
        "country_code": "HU",
        "graduation_year": 2026,
    },
    {
        "username": "efgh34",
        "email": "efgh34@std.edujobs.uni",
        "user_type_code": "student",
        "study_mode_code": "nappali",
        "degree_level_name": "BA",
        "study_program_name": "Általános iskolai tanító",
        "city_name": "Eger",
        "postal_code": "3300",
        "country_code": "HU",
    },
    # Koordinátor
    {
        "username": "kusper",
        "email": "kusper@edujobs.uni",
        "user_type_code": "coordinator",
        "organization": COORD_ORG,
        "title": COORD_TITLE,
        "city_name": "Eger",
        "postal_code": "3000",
        "country_code": "HU",
    },
    {
        "username": "szucsi",
        "email": "szucsi@edujobs.uni",
        "user_type_code": "coordinator",
        "organization": COORD_ORG,
        "title": COORD_TITLE,
        "city_name": "Jászberény",
        "postal_code": "5100",
        "country_code": "HU",
    },
    {
        "username": "kovasz",
        "email": "kovasz@edujobs.uni",
        "user_type_code": "coordinator",
        "organization": COORD_ORG,
        "title": COORD_TITLE,
        "city_name": "Eger",
        "postal_code": "3000",
        "country_code": "HU",
    },
    {
        "username": "birocs",
        "email": "birocs@edujobs.uni",
        "user_type_code": "coordinator",
        "organization": "Informatikai Kar",
        "title": "Kari koordinátor",
        "city_name": "Eger",
        "postal_code": "3000",
        "country_code": "HU",
    },
    # Cég
    {
        "username": "taipofmv",
        "email": "contact@taipofmv.com",
        "user_type_code": "company",
        "company_name": "TAIPO FMV Ltd.",
        "city_name": "Budapest",
        "postal_code": "1117",
        "country_code": "HU",
    },
    # Faker extra diákok
]

# setup determinism based on earlier advice
random.seed(24413)

# Generáljunk még pár random diákot
for _ in range(50):
    # 1 betű, utána 5 véletlenszerű betű/szám keverve
    first_char = random.choice(string.ascii_lowercase)
    rest_chars = ''.join(random.choices(string.ascii_lowercase + string.digits, k=5))
    username = first_char + rest_chars

    # Csak a diákok kapnak @std prefixet
    email_domain = "std.edujobs.uni" # Mivel a generált mind diák ("student" típusú)

    sample_users.append({
        "username": username,
        "email": f"{username}@{email_domain}",
        "user_type_code": "student",
        "study_mode_code": fake.random_element(elements=["nappali", "levelező", "távoktatás"]),
        "degree_level_name": fake.random_element(elements=["FOSZ", "BA", "BSc", "MA", "MSc"]),
        "study_program_name": fake.random_element(elements=[
            "Programtervező informatikus",
            "Programtervező matematikus",
            "Mérnök informatikus",
            "Gazdaságinformatikus",
            "Általános iskolai tanító",
            "Általános iskolai tanár",
            "Gyógypedagógus",
            "Óvodapedagógus",
        ]),
        "city_name": fake.city(),
        "postal_code": fake.postcode(),
        "country_code": fake.random_element(elements=["HU"]),
    })
