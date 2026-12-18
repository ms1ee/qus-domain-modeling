"""Input validation rules for user, book, and circulation data.

Every validator returns a tuple (is_valid: bool, error_message: str).
"""
import re
from datetime import datetime

from config import settings


class Validator:
    """Collection of validation helpers."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    PASSWORD_PATTERN = re.compile(r"\S+")
    NAME_PATTERN = re.compile(r"\w[\w .'\-\u00b7]*")
    FREE_TEXT_PATTERN = re.compile(r"[^\x00-\x1f\x7f]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*")
    CONTACT_PATTERN = re.compile(r"[\w@.+\-() ]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

    @staticmethod
    def _check_text(value, field, min_len, max_len, pattern=None, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{field} contains invalid characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", settings.STUDENT_ID_MIN_LENGTH,
                                settings.STUDENT_ID_MAX_LENGTH, self.STUDENT_ID_PATTERN)

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < settings.PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {settings.PASSWORD_MIN_LENGTH} characters."
        if len(text) > settings.PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {settings.PASSWORD_MAX_LENGTH} characters."
        if not self.PASSWORD_PATTERN.fullmatch(text):
            return False, "Password cannot contain spaces or other whitespace."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20, self.NAME_PATTERN)

    def validate_contact(self, value):
        return self._check_text(value, "Contact", 1, 30, self.CONTACT_PATTERN, required=False)

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30, self.FREE_TEXT_PATTERN)

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 1, 30, self.BOOK_ID_PATTERN)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20, self.FREE_TEXT_PATTERN)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, self.FREE_TEXT_PATTERN, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, self.FREE_TEXT_PATTERN, required=False)

    def validate_date(self, value):
        """Validate a strict YYYY-MM-DD calendar date."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: the month or day does not exist."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value):
        """Validate a non-negative integer quantity."""
        text = "" if value is None else str(value).strip()
        if not text.isdigit():
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, "Stock quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
