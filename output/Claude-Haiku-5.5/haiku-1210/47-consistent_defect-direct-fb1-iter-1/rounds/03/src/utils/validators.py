"""Input validation. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z]+(?:[ .'\-][\u4e00-\u9fa5A-Za-z]+)*$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]*$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def clean_text(value):
    """Convert a value to a stripped string ("" for None)."""
    return "" if value is None else str(value).strip()


class Validator:
    """Input validation rules for users, books and circulation."""

    def _check_text(self, value, label, min_len, max_len, required=True):
        text = "" if value is None else str(value)
        if text == "":
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if _CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, error = self._check_text(value, "Student ID", 1, 30)
        if not ok:
            return ok, error
        if not _STUDENT_RE.match(str(value)):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        return self._check_text(value, "Password", 6, 40)

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not _NAME_RE.match(str(value)):
            return False, "Name may contain only Chinese characters, English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if _PHONE_RE.match(text) or _EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = "" if value is None else str(value)
        if not _DATE_RE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not _BOOK_ID_RE.match(str(value)):
            return False, "Book ID may contain only letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_non_negative_int(self, value, label="Stock quantity"):
        text = "" if value is None else str(value).strip()
        if text == "":
            return False, f"{label} cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, f"{label} must be a whole number."
        if number < 0:
            return False, f"{label} cannot be negative."
        return True, ""


validator = Validator()
