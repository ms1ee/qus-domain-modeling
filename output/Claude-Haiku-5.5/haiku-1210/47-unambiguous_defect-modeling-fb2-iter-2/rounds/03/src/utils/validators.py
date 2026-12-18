"""Input validation rules for users, books, dates and quantities."""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

FORBIDDEN_CHARACTERS = set("<>;'\"`\\")
MAX_STOCK = 100000

_STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]{4,10}")
_BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]{1,30}")
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STOCK_PATTERN = re.compile(r"[0-9]+")
_PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")


class Validator:
    """Collection of validation functions. Each returns (bool valid, str error)."""

    @staticmethod
    def _has_illegal_characters(text):
        return any(ord(ch) < 32 or ord(ch) == 127 or ch in FORBIDDEN_CHARACTERS for ch in text)

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} is too long (maximum {max_len} characters)."
        if len(text) < min_len:
            return False, f"{field} is too short (minimum {min_len} characters)."
        if self._has_illegal_characters(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (use 4-10 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (use 4-10 characters)."
        if not _STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, "Password contains control characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_search_keyword(self, value):
        return self._check_text(value, "Keyword", 1, 30)

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information is too long (maximum 30 characters)."
        if _PHONE_PATTERN.fullmatch(text) or _EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not _BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens."
        return True, ""

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not _DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity cannot exceed {MAX_STOCK}."
        return True, ""


validator = Validator()
