"""Input validation rules for user-supplied data."""
import datetime
import re

from config.settings import (
    MAX_PASSWORD_LENGTH,
    MAX_STUDENT_ID_LENGTH,
    MIN_PASSWORD_LENGTH,
    MIN_STUDENT_ID_LENGTH,
)

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_RE = re.compile(r"\d+")


def _text(value):
    """Convert a value to stripped text ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def clean_optional(value):
    """Return stripped text, or None when the value is empty or missing."""
    text = _text(value)
    return text if text else None


class Validator:
    """Validation rules. Every method returns (bool valid, str error_message)."""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < MIN_STUDENT_ID_LENGTH or len(text) > MAX_STUDENT_ID_LENGTH:
            return False, f"Student ID must be {MIN_STUDENT_ID_LENGTH}-{MAX_STUDENT_ID_LENGTH} characters long."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may contain only Chinese characters, English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters long."
        if _CONTROL_RE.search(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: a phone number or an email address."""
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number (digits, + - spaces) or an email address."

    def validate_book_name(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be at most 30 characters."
        if _CONTROL_RE.search(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be at most 20 characters."
        if _CONTROL_RE.search(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        if _CONTROL_RE.search(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        if _CONTROL_RE.search(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_stock(self, value):
        """Stock quantity: a non-negative whole number."""
        text = _text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not _INT_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Stock quantity must not exceed 100000."
        return True, ""

    def validate_date(self, value):
        """Date in YYYY-MM-DD format that exists in the calendar."""
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use the format YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "The date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        if clean_optional(value) is None:
            return True, ""
        return self.validate_date(value)

    @staticmethod
    def parse_date(value):
        """Return a datetime.date for a valid YYYY-MM-DD string, otherwise None."""
        ok, _ = Validator().validate_date(value)
        if not ok:
            return None
        return datetime.date.fromisoformat(_text(value))


validator = Validator()
