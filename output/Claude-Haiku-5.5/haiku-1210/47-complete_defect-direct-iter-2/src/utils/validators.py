"""Input validation rules for the Library Management System.

Every validator returns a tuple (bool valid, str error_message). The error message is an
empty string when the value is valid.
"""
import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_NAME = re.compile(r"[\w][\w .'\-]*")
_BOOK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_PHONE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INTEGER = re.compile(r"\d+")


def _text(value):
    return "" if value is None else str(value).strip()


class Validator:
    """Collection of field-level validation rules."""

    def _check_text(self, value, max_length, label):
        if _CONTROL_CHARS.search(value):
            return False, f"{label} contains invalid control characters."
        if len(value) > max_length:
            return False, f"{label} must be at most {max_length} characters."
        return True, ""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) > 64:
            return False, "Password must be at most 64 characters."
        if _CONTROL_CHARS.search(raw):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        ok, msg = self._check_text(text, 20, "Name")
        if not ok:
            return ok, msg
        if not _NAME.fullmatch(text):
            return False, "Name may only contain letters (English or Chinese), digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_contact(self, value):
        """Optional contact: phone number or e-mail address."""
        text = _text(value)
        if not text:
            return True, ""
        ok, msg = self._check_text(text, 30, "Contact")
        if not ok:
            return ok, msg
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        return self._check_text(text, 30, "Book title")

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._check_text(text, 20, "Author")

    def validate_category(self, value):
        """Optional category, up to 10 characters."""
        text = _text(value)
        if not text:
            return True, ""
        return self._check_text(text, 10, "Category")

    def validate_publisher(self, value):
        """Optional publisher, up to 30 characters."""
        text = _text(value)
        if not text:
            return True, ""
        return self._check_text(text, 30, "Publisher")

    def validate_date(self, value):
        """Date in YYYY-MM-DD format that exists in the calendar."""
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        """Optional date: blank is accepted, otherwise must be YYYY-MM-DD."""
        if _text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = _text(value)
        if not text:
            return False, "A number is required."
        if not _INTEGER.fullmatch(text):
            return False, "Value must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Value is too large (maximum 1000000)."
        return True, ""

    def validate_role_flag(self, value):
        text = _text(value)
        if text in ("0", "1"):
            return True, ""
        return False, "Role must be 0 (regular user) or 1 (administrator)."


validator = Validator()
