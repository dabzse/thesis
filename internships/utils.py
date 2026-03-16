from io import BytesIO

from django.conf import settings
from pypdf import PdfReader, PdfWriter
from weasyprint import HTML


def generate_protected_pdf(html_content, password=None, metadata=None):
    """
    hu: Generál egy PDF-et HTML-ből a WeasyPrint segítségével, és védi egy jelszóval a pypdf segítségével.
    en: Generates a PDF from HTML using WeasyPrint and protects it with a password using pypdf.
    """
    # 1. PDF készítése WeasyPrint segítségével
    # 1. Generate PDF with WeasyPrint
    pdf_buffer = BytesIO()

    # Static files handling for WeasyPrint
    # We use a base_url to resolve relative paths in the HTML/CSS
    base_url = getattr(settings, "WEASYPRINT_BASEURL", settings.STATIC_ROOT)

    HTML(string=html_content, base_url=base_url).write_pdf(target=pdf_buffer)
    pdf_buffer.seek(0)

    # 2. PDF védelem és metaadatok hozzáadása pypdf segítségével
    # 2. Add protection and metadata with pypdf
    writer = PdfWriter()
    reader = PdfReader(pdf_buffer)

    for page in reader.pages:
        writer.add_page(page)

    if metadata:
        writer.add_metadata(metadata)

    if password:
        # A felhasználói jelszó None/üres -> bárki megnézheti.
        # A tulajdonosi jelszó be van állítva -> csak ezzel módosítható.
        # Korlátozás: Csak nyomtatás engedélyezett, szerkesztés/másolás nem.
        # User password is None/empty -> anyone can view.
        # Owner password is set -> required to change permissions or edit.
        # Permissions: 0b0104 allows printing (bit 3).
        # We allow printing but restrict everything else.
        writer.encrypt(
            user_password="", owner_password=password, permissions_flag=0b0100
        )

    final_buffer = BytesIO()
    writer.write(final_buffer)
    final_buffer.seek(0)
    return final_buffer
