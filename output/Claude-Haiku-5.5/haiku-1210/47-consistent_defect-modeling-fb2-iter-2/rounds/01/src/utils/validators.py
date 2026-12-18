"""Input validation helpers used by services and menus.

Every validator returns a tuple (bool valid, str error_message).
"""
import re
from datetime import datetime

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
INT_RE = re.compile(r"\d{1,9}")

STUDENT_ID_MAX = 20
PASSWORD_MIN = 6
PASSWORD_MAX = 32


class Validator:
    """Collection of field-level validation rules."""

    def _check_text(self, value, field, min_len, max_len, pattern=None, pattern_message=None):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be between {min_len} and {max_len} characters."
        if CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_message or f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(
            value, "Student ID", 1, STUDENT_ID_MAX, STUDENT_ID_RE,
            "Student ID may only contain letters and digits.",
        )

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN:
            return False, f"Password must be at least {PASSWORD_MIN} characters long."
        if len(raw) > PASSWORD_MAX:
            return False, f"Password cannot exceed {PASSWORD_MAX} characters."
        if CONTROL_CHARS.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(
            value, "Name", 1, 20, NAME_RE,
            "Name may only contain Chinese characters, letters, spaces, and . ' -",
        )

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if PHONE_RE.fullmatch(text) or EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        return self._check_text(
            value, "Book ID", 1, 30, BOOK_ID_RE,
            "Book ID may only contain letters, digits and hyphens.",
        )

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self._check_text(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self._check_text(text, "Publisher", 1, 30)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty."
        if not DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = "" if value is None else str(value).strip()
        if not INT_RE.fullmatch(text):
            return False, "Value must be a non-negative whole number."
        return True, ""

    def validate_keyword(self, value):
        return self._check_text(value, "Keyword", 1, 30)

    def validate_file_path(self, value):
        return self._check_text(value, "File path", 1, 260)


validator = Validator()
