"""Input validation rules used by the command-line interface and services."""
import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_ILLEGAL_TEXT_CHARS = set("<>\\;")

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64


def _clean(value):
    return "" if value is None else str(value).strip()


def _has_illegal_chars(text):
    return bool(_CONTROL_CHARS.search(text)) or any(ch in _ILLEGAL_TEXT_CHARS for ch in text)


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    _STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID = re.compile(r"[A-Za-z0-9\-_.]+")
    _NAME = re.compile(r"[\w .'\-]+")
    _DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    _PHONE = re.compile(r"[0-9+\-() ]+")
    _EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

    def validate_student_id(self, value):
        v = _clean(value)
        if not v:
            return False, "Student ID cannot be empty."
        if len(v) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self._STUDENT_ID.fullmatch(v):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot consist only of spaces."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, (f"Password is too weak: it must be at least {PASSWORD_MIN_LENGTH} "
                           "characters long.")
        if not re.search(r"[A-Za-z]", text) or not re.search(r"[0-9]", text):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        v = _clean(value)
        if not v:
            return False, "Name cannot be empty."
        if len(v) > 20:
            return False, "Name must be 1-20 characters."
        if not self._NAME.fullmatch(v):
            return False, ("Name may only contain letters (English or Chinese), digits, "
                           "spaces, dots, hyphens and apostrophes.")
        return True, ""

    def validate_text(self, value, field, max_len, required=True):
        v = _clean(value)
        if not v:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(v) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if _has_illegal_chars(v):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_search_keyword(self, value):
        v = _clean(value)
        if not v:
            return False, "Search keyword cannot be empty."
        if len(v) > 30:
            return False, "Search keyword must be at most 30 characters."
        if _has_illegal_chars(v):
            return False, "Search keyword contains illegal characters."
        return True, ""

    def validate_book_id(self, value):
        v = _clean(value)
        if not v:
            return False, "Book ID cannot be empty."
        if len(v) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self._BOOK_ID.fullmatch(v):
            return False, ("Book ID may only contain letters, digits, hyphens, "
                           "underscores and dots (ISBN recommended).")
        return True, ""

    def validate_date(self, value):
        v = _clean(value)
        if not self._DATE.fullmatch(v):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if _clean(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_tel(self, value):
        v = _clean(value)
        if v == "":
            return True, ""
        if len(v) > 30:
            return False, "Contact information must be at most 30 characters."
        if self._PHONE.fullmatch(v) or self._EMAIL.fullmatch(v):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_non_negative_int(self, value, field="Value"):
        v = _clean(value)
        if v == "":
            return False, f"{field} cannot be empty."
        if not re.fullmatch(r"[0-9]+", v):
            return False, f"{field} must be a non-negative whole number."
        if int(v) > 1000000000:
            return False, f"{field} is too large."
        return True, ""


validator = Validator()
