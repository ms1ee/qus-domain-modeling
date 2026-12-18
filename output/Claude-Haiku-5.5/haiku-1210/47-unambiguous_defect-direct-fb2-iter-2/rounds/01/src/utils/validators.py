"""Input validation rules shared by the command-line interface and services.

Every validator returns (bool valid, str error_message). The message is an
empty string when the value is valid.
"""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^\w[\w .'\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ()]*$")
_EMAIL_RE = re.compile(r"^[\w.+\-]+@[\w\-]+(\.[\w\-]+)+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _text(value):
    return "" if value is None else str(value).strip()


class Validator:
    """Validation rules for user, book and circulation input."""

    @staticmethod
    def _check_length(value, label, min_len, max_len):
        text = _text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_length(value, "Student ID", 4, 20)
        if not ok:
            return ok, msg
        if not _STUDENT_ID_RE.match(_text(value)):
            return False, "Student ID may only contain letters and digits (no spaces or symbols)."
        return True, ""

    def validate_password(self, value):
        pwd = "" if value is None else str(value)
        if not pwd:
            return False, "Password cannot be empty."
        if len(pwd) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(pwd) > PASSWORD_MAX_LENGTH:
            return False, f"Password must not exceed {PASSWORD_MAX_LENGTH} characters."
        if any(ch.isspace() for ch in pwd):
            return False, "Password cannot contain spaces."
        if _CONTROL_CHARS.search(pwd):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not _NAME_RE.match(_text(value)):
            return False, "Name may contain letters (English or Chinese), digits, spaces, '.', \"'\" and '-'."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: empty is valid; otherwise a phone number or email."""
        text = _text(value)
        if not text:
            return True, ""
        ok, msg = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if _PHONE_RE.match(text) or _EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        ok, msg = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not _BOOK_ID_RE.match(_text(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value):
        """Optional category: empty is valid; otherwise 1-10 characters."""
        if not _text(value):
            return True, ""
        return self._check_length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Optional publisher: empty is valid; otherwise 1-30 characters."""
        if not _text(value):
            return True, ""
        return self._check_length(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Strict YYYY-MM-DD date that must exist on the calendar."""
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2023-09-01)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        """Optional date: empty is valid; otherwise must be a valid YYYY-MM-DD date."""
        if not _text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        """Stock quantity: a non-negative whole number."""
        text = _text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a non-negative whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 1000000:
            return False, "Stock quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
