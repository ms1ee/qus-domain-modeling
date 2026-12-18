"""Input validation rules. Every validator returns (is_valid, error_message)."""
import re
from datetime import date, datetime

from config.settings import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_UNSAFE_CHARS_RE = re.compile(r"[\x00-\x1f\x7f<>;'\"`\\]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_TEL_RE = re.compile(r"[0-9A-Za-z+\-\s()@.]+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STOCK_RE = re.compile(r"[0-9]{1,7}")


class Validator:
    """Collection of input and data validation rules."""

    @staticmethod
    def _to_text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, field, min_len, max_len, required=True, pattern=None):
        text = self._to_text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if not (min_len <= len(text) <= max_len):
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if _UNSAFE_CHARS_RE.search(text):
            return False, f"{field} contains illegal characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{field} contains invalid characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", STUDENT_ID_MIN_LENGTH,
                                STUDENT_ID_MAX_LENGTH, pattern=_STUDENT_ID_RE)

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must not exceed {PASSWORD_MAX_LENGTH} characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_tel(self, value):
        return self._check_text(value, "Contact", 1, 30, required=False, pattern=_TEL_RE)

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 1, 30, pattern=_BOOK_ID_RE)

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_keyword(self, value):
        return self._check_text(value, "Search keyword", 1, 30)

    def validate_date(self, value):
        """Validate a date given as YYYY-MM-DD text, or as a date/datetime object."""
        if isinstance(value, (date, datetime)):
            return True, ""
        text = self._to_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        if value is None or (isinstance(value, str) and not value.strip()):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._to_text(value)
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
