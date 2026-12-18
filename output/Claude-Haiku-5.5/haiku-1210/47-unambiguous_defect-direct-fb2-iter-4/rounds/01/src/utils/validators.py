"""Input validation rules shared by services and the command-line interface."""
import datetime
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

MAX_INPUT_LENGTH = 200

_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_STUDENT_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUANTITY_RE = re.compile(r"\d{1,9}")


def _text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in value)


class Validator:
    """Validates user-supplied values. Every method returns (bool valid, str error)."""

    def validate_student_id(self, value):
        v = _text(value)
        if not v:
            return False, "Student ID cannot be empty."
        if len(v) < 4:
            return False, "Student ID must be at least 4 characters."
        if len(v) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_RE.fullmatch(v):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        v = _text(value)
        if not v:
            return False, "Name cannot be empty."
        if len(v) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME_RE.fullmatch(v):
            return False, "Name may contain only Chinese/English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        v = "" if value is None else str(value)
        if not v:
            return False, "Password cannot be empty."
        if len(v) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(v) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        if any(ch.isspace() for ch in v):
            return False, "Password cannot contain spaces."
        if _has_control_chars(v):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_contact(self, value):
        v = _text(value)
        if not v:
            return True, ""
        if len(v) > 30:
            return False, "Contact cannot exceed 30 characters."
        if "@" in v:
            if not _EMAIL_RE.fullmatch(v):
                return False, "Contact email format is invalid."
            return True, ""
        if not _PHONE_RE.fullmatch(v):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_book_title(self, value):
        v = _text(value)
        if not v:
            return False, "Book title cannot be empty."
        if len(v) > 30:
            return False, "Book title cannot exceed 30 characters."
        if _has_control_chars(v):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_book_id(self, value):
        v = _text(value)
        if not v:
            return False, "Book ID cannot be empty."
        if len(v) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(v):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_author(self, value):
        v = _text(value)
        if not v:
            return False, "Author cannot be empty."
        if len(v) > 20:
            return False, "Author cannot exceed 20 characters."
        if _has_control_chars(v):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        v = _text(value)
        if not v:
            return True, ""
        if len(v) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        v = _text(value)
        if not v:
            return True, ""
        if len(v) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_date(self, value):
        v = _text(value)
        if not v:
            return False, "Date cannot be empty."
        if not _DATE_RE.fullmatch(v):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(v)
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not _text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        v = _text(value)
        if not v:
            return False, "Quantity cannot be empty."
        if not _QUANTITY_RE.fullmatch(v):
            return False, "Quantity must be a non-negative whole number."
        return True, ""

    def validate_path(self, value):
        v = _text(value)
        if not v:
            return False, "Path cannot be empty."
        if len(v) > 260:
            return False, "Path is too long."
        if _has_control_chars(v):
            return False, "Path contains invalid characters."
        return True, ""


validator = Validator()
