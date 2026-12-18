"""Input validation rules for user, book and circulation data."""
import re
from datetime import datetime

from config import settings

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INT_RE = re.compile(r"[0-9]+")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]*")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def first_error(*results):
    """Given (ok, message) tuples, return the first error message or None."""
    for ok, message in results:
        if not ok:
            return message
    return None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class Validator:
    """Validation rules. Every method returns (bool valid, str error)."""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or symbols)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) > settings.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {settings.MAX_PASSWORD_LENGTH} characters."
        if _CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not all(ch.isalpha() or ch in " .-'" for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_book_title(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be 1-30 characters."
        if _CONTROL_RE.search(text):
            return False, "Book title contains illegal control characters."
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be 1-20 characters."
        if _CONTROL_RE.search(text):
            return False, "Author contains illegal control characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _EMAIL_RE.fullmatch(text) or _PHONE_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if _text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Stock quantity"):
        text = _text(value)
        if not _INT_RE.fullmatch(text):
            return False, f"{label} must be a non-negative integer."
        if int(text) > 10_000_000:
            return False, f"{label} is unreasonably large."
        return True, ""


validator = Validator()
