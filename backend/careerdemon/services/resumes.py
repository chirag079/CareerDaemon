"""Resume file text extraction with strict type and size limits."""

from io import BytesIO

from docx import Document
from pypdf import PdfReader

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_PAGES = 30
MAX_RESUME_CHARACTERS = 100_000
SUPPORTED_EXTENSIONS = {".pdf", ".docx"}


class ResumeParsingError(ValueError):
    """Raised when a resume cannot be safely parsed."""


def extract_resume_text(filename: str, content: bytes) -> str:
    """Extract text from a PDF or DOCX resume without persisting the original file."""
    if not content:
        raise ResumeParsingError("The uploaded resume is empty.")
    if len(content) > MAX_RESUME_BYTES:
        raise ResumeParsingError("Resume exceeds the 5 MB upload limit.")

    extension = "." + filename.rsplit(".", maxsplit=1)[-1].lower() if "." in filename else ""
    if extension not in SUPPORTED_EXTENSIONS:
        raise ResumeParsingError("Only PDF and DOCX resumes are supported.")

    try:
        if extension == ".pdf":
            reader = PdfReader(BytesIO(content), strict=True)
            if len(reader.pages) > MAX_RESUME_PAGES:
                raise ResumeParsingError("Resume exceeds the 30-page limit.")
            extracted = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            document = Document(BytesIO(content))
            parts = [paragraph.text for paragraph in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
            extracted = "\n".join(parts)
    except ResumeParsingError:
        raise
    except Exception as exc:
        raise ResumeParsingError(
            "The file could not be read as a valid PDF or DOCX document."
        ) from exc

    normalized = "\n".join(line.strip() for line in extracted.splitlines() if line.strip())
    if not normalized:
        raise ResumeParsingError(
            "No selectable text was found. Scanned-image resumes are not supported yet."
        )
    if len(normalized) > MAX_RESUME_CHARACTERS:
        raise ResumeParsingError("Extracted resume text exceeds the 100,000-character limit.")
    return normalized
