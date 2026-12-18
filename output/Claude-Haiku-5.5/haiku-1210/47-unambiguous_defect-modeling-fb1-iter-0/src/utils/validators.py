"""Input validation rules for user and book data."""
import re
from datetime import datetime

from config.settings import (
    DATE_FORMAT,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_TEL_RE = re.compile(r"[0-9+\-() ]+")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_RE = re.compile(r"\d+")
_NAME_EXTRA_CHARS = set(" .-'\u00b7")


class Validator:
    """Validation helpers. Every validate_* method returns (bool valid, str error)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_required(self, value):
        if not self._text(value):
            return False, "This field cannot be empty."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < STUDENT_ID_MIN_LENGTH:
            return False, f"Student ID is too short (must be {STUDENT_ID_MIN_LENGTH}-{STUDENT_ID_MAX_LENGTH} characters)."
        if len(text) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID is too long (must be {STUDENT_ID_MIN_LENGTH}-{STUDENT_ID_MAX_LENGTH} characters)."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters."
        if not all(ch.isalpha() or ch in _NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain whitespace."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if _EMAIL_RE.fullmatch(text) or _TEL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be at most 30 characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name must be at most 20 characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""  # optional
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""  # optional
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, f"Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-01-31)."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "This date does not exist."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not text:
            return False, "A number is required."
        if not _INT_RE.fullmatch(text):
            return False, "Must be a non-negative integer."
        return True, ""


validator = Validator()
