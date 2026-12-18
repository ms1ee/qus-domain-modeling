"""Input validation helpers. All validators return (bool valid, str error)."""
import datetime
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
_NAME_RE = re.compile(r"(?:[^\W\d_]|[ .'\-·])+")
_TEL_RE = re.compile(r"[A-Za-z0-9@.+\-\s()]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_INT_RE = re.compile(r"\d+")


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def validate_student_id(self, value):
        text = self._text(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = self._text(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_name(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not _TEL_RE.fullmatch(text):
            return False, "Contact may only contain digits, letters and + - ( ) @ . or spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_text(self, value, field, max_len, min_len=1, required=True):
        text = self._text(value)
        if not text.strip():
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if _CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_non_negative_int(self, value, field="Value"):
        text = self._text(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        if not _INT_RE.fullmatch(text):
            return False, f"{field} must be a non-negative whole number."
        if int(text) > 1_000_000:
            return False, f"{field} is too large."
        return True, ""


validator = Validator()
