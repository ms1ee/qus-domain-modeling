"""Input validation helpers for user, book and circulation data."""

import re
from datetime import datetime

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64

_FORBIDDEN_TEXT = re.compile(r"[\x00-\x1f<>\"'`;\\]")


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def first_error(checks):
    """Given a list of (valid, error) tuples, return the first error message or None."""
    for ok, err in checks:
        if not ok:
            return err
    return None


def parse_non_negative_int(value):
    """Return the value as a non-negative int, or None if invalid."""
    try:
        number = int(clean_text(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\w .\-]+")
    TEL_RE = re.compile(r"[0-9+()\- ]+|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        """Password strength: cannot be empty; 8-64 characters, letters and digits only,
        containing at least one letter and one digit."""
        if value is None or not str(value).strip():
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too weak: it must be at least {PASSWORD_MIN_LENGTH} characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Password may only contain letters and digits."
        if not re.search(r"[A-Za-z]", text) or not re.search(r"\d", text):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain letters (Chinese or English), digits, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_text(self, value, field_name, max_len, required=True):
        text = clean_text(value)
        if not text:
            if required:
                return False, f"{field_name} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field_name} must be at most {max_len} characters."
        if _FORBIDDEN_TEXT.search(text):
            return False, f"{field_name} contains illegal characters (< > \" ' ` ; \\ or control characters)."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Check the month and day values."
        return True, ""

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not text:
            return False, "Value cannot be empty."
        if parse_non_negative_int(text) is None:
            return False, "Value must be a non-negative integer."
        return True, ""


validator = Validator()
