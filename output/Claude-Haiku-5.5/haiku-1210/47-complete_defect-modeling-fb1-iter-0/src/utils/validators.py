"""Input validation helpers used across the system."""
import re
from datetime import datetime

_ILLEGAL_CHARS_RE = re.compile(r"[<>;`\\\x00-\x1f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .\-]*")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_QUANTITY = 1000000
MAX_PASSWORD_LENGTH = 64


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _check_text(value, label, max_len, required=True):
    text = clean_text(value)
    if not text:
        if required:
            return False, f"{label} cannot be empty."
        return True, ""
    if len(text) > max_len:
        return False, f"{label} must be at most {max_len} characters (got {len(text)})."
    if _ILLEGAL_CHARS_RE.search(text):
        return False, f"{label} contains illegal characters."
    return True, ""


class Validator:
    """Collection of field-level validation rules. Each method returns (bool valid, str error)."""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots and hyphens."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        return True, ""

    def validate_contact(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _EMAIL_RE.fullmatch(text) or _PHONE_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return _check_text(value, "Book title", 30)

    def validate_author(self, value):
        return _check_text(value, "Author", 20)

    def validate_category(self, value):
        return _check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return _check_text(value, "Publisher", 30, required=False)

    def validate_keyword(self, value):
        return _check_text(value, "Keyword", 30)

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Quantity"):
        text = clean_text(value)
        try:
            number = int(text)
        except ValueError:
            return False, f"{label} must be a whole number."
        if number < 0:
            return False, f"{label} cannot be negative."
        if number > MAX_QUANTITY:
            return False, f"{label} is too large (maximum {MAX_QUANTITY})."
        return True, ""


validator = Validator()
