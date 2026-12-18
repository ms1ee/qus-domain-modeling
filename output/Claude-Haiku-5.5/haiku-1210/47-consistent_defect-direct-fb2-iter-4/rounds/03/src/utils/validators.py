"""Input validation rules for user-entered data."""

import datetime
import re

from config.settings import PASSWORD_MIN_LENGTH

# Data validation limits (PRD section 3.2.1).
STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MAX_LENGTH = 32

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_./]*")
_PHONE_RE = re.compile(r"[0-9+\-() ]+")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DIGITS_RE = re.compile(r"\d+")


class Validator:
    @staticmethod
    def _check_text(value, label, max_len, allow_empty=False):
        text = "" if value is None else str(value).strip()
        if not text:
            if allow_empty:
                return True, ""
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 characters, letters and digits only (no spaces or special characters)."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID cannot exceed {STUDENT_ID_MAX_LENGTH} characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        """Password: 6-32 characters (PRD section 3.2.1)."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 20)
        if not ok:
            return ok, error
        if not _NAME_RE.fullmatch(str(value).strip()):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, error
        if not _BOOK_ID_RE.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits, '-', '_', '.' and '/'."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, allow_empty=True)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, allow_empty=True)

    def validate_date(self, value, allow_empty=False):
        text = "" if value is None else str(value).strip()
        if not text:
            if allow_empty:
                return True, ""
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        return self.validate_date(value, allow_empty=True)

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _DIGITS_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Stock quantity is unrealistically large (maximum 1000000)."
        return True, ""


validator = Validator()
