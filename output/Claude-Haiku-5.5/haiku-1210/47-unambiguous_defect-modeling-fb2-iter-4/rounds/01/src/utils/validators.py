"""Input validation rules shared by the CLI and the service layer."""
import re
from datetime import datetime

from config.settings import (PASSWORD_MAX_LEN, PASSWORD_MIN_LEN,
                             STUDENT_ID_MAX_LEN, STUDENT_ID_MIN_LEN)

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\w .'\-]+")
_TEL_RE = re.compile(r"[0-9+\-() ]+")
_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_RE = re.compile(r"[0-9]{1,6}")


def clean_text(value):
    """Convert to stripped string; None becomes ''."""
    return "" if value is None else str(value).strip()


class Validator:
    @staticmethod
    def _length(value, field, min_len, max_len):
        if not value:
            return False, f"{field} cannot be empty."
        if len(value) < min_len or len(value) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if _CONTROL_RE.search(value):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        v = clean_text(value)
        ok, msg = self._length(v, "Student ID", STUDENT_ID_MIN_LEN, STUDENT_ID_MAX_LEN)
        if not ok:
            return ok, msg
        if not _STUDENT_ID_RE.fullmatch(v):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        v = "" if value is None else str(value)
        if not v:
            return False, "Password cannot be empty."
        if len(v) < PASSWORD_MIN_LEN:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LEN} characters)."
        if len(v) > PASSWORD_MAX_LEN:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LEN} characters)."
        if _CONTROL_RE.search(v):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        v = clean_text(value)
        ok, msg = self._length(v, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not _NAME_RE.fullmatch(v):
            return False, "Name may contain letters, digits, spaces, dots, apostrophes and hyphens only."
        return True, ""

    def validate_tel(self, value):
        v = clean_text(value)
        if not v:
            return True, ""
        if len(v) > 30:
            return False, "Contact information is too long (maximum 30 characters)."
        if _TEL_RE.fullmatch(v) or _EMAIL_RE.fullmatch(v):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        v = clean_text(value)
        ok, msg = self._length(v, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not _BOOK_ID_RE.fullmatch(v):
            return False, "Book ID may contain letters, digits and hyphens only (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._length(clean_text(value), "Book title", 1, 30)

    def validate_author(self, value):
        return self._length(clean_text(value), "Author", 1, 20)

    def validate_category(self, value):
        v = clean_text(value)
        if not v:
            return True, ""
        return self._length(v, "Category", 1, 10)

    def validate_publisher(self, value):
        v = clean_text(value)
        if not v:
            return True, ""
        return self._length(v, "Publisher", 1, 30)

    def validate_date(self, value):
        v = clean_text(value)
        if not v:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(v):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_stock(self, value):
        v = clean_text(value)
        if not v:
            return False, "Stock quantity cannot be empty."
        if not _INT_RE.fullmatch(v):
            return False, "Stock quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""

    def validate_keyword(self, value):
        v = clean_text(value)
        if not v:
            return False, "Keyword cannot be empty."
        if len(v) > 30:
            return False, "Keyword is too long (maximum 30 characters)."
        if _CONTROL_RE.search(v):
            return False, "Keyword contains illegal characters."
        return True, ""

    @staticmethod
    def to_non_negative_int(value):
        """Return a non-negative int or None if the value is not one."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        text = clean_text(value)
        if re.fullmatch(r"[0-9]+", text):
            return int(text)
        return None


validator = Validator()
