"""Input validation rules shared by the CLI and the service layer.

Every validator returns a tuple (is_valid: bool, error_message: str).
"""
import re
from datetime import datetime

from config.settings import DATE_FORMAT

_ILLEGAL_TEXT = re.compile(r"[\x00-\x1f\x7f<>;\"`\\]")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_NAME = re.compile(r"[\w\s.'\-]+")
_CONTACT = re.compile(r"[0-9A-Za-z+\-()@. ]+")
_BOOK_ID = re.compile(r"[0-9A-Za-z\-_.]+")
_INTEGER = re.compile(r"\d{1,9}")


class Validator:
    """Validation rules for user, book and circulation input."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if _ILLEGAL_TEXT.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 20)
        if not ok:
            return ok, error
        if not _NAME.fullmatch(self._clean(value)):
            return False, "Name may only contain letters, digits, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_contact(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        ok, error = self._check_text(text, "Contact", 30)
        if not ok:
            return ok, error
        if not _CONTACT.fullmatch(text):
            return False, "Contact may only contain phone or email characters."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, error
        if not _BOOK_ID.fullmatch(self._clean(value)):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid calendar date. Use YYYY-MM-DD."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def parse_non_negative_int(self, value):
        """Return the integer value, or None if the value is not a non-negative integer."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        text = self._clean(value)
        if _INTEGER.fullmatch(text):
            return int(text)
        return None

    def validate_non_negative_int(self, value):
        if self.parse_non_negative_int(value) is None:
            return False, "Please enter a non-negative whole number."
        return True, ""


validator = Validator()
