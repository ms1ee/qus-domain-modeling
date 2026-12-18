"""Input validation rules. Every validator returns (is_valid, error_message)."""

import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f<>]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
_NAME = re.compile(r"[\u4e00-\u9fa5A-Za-z0-9 ._\-\u00b7]+")
_PHONE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def clean_text(value):
    """Return the value as a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def blank_to_none(value):
    """Return the stripped value, or None when it is blank."""
    text = clean_text(value)
    return text or None


class Validator:
    """Field-level validation rules for user and book data."""

    @staticmethod
    def _required_text(value, label, max_len, pattern=None, pattern_message=None):
        text = clean_text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_message or f"{label} contains invalid characters."
        return True, ""

    @staticmethod
    def _optional_text(value, label, max_len):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        return self._required_text(
            value, "Name", 20, _NAME,
            "Name may only contain Chinese characters, letters, digits, spaces, dots and hyphens.",
        )

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 32:
            return False, "Password cannot exceed 32 characters."
        if any(ch.isspace() for ch in raw):
            return False, "Password cannot contain whitespace."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address."""
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._required_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._required_text(value, "Author", 20)

    def validate_category(self, value):
        return self._optional_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._optional_text(value, "Publisher", 30)

    def validate_date(self, value):
        """Required date in YYYY-MM-DD format that must be a real calendar date."""
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = clean_text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 1000000:
            return False, "Stock quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
