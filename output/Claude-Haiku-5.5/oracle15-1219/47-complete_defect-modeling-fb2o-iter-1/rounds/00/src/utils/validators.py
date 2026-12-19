"""Input validation helpers used by the CLI and services."""
import re
from datetime import datetime


def clean(value) -> str:
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    TEL_PATTERN = re.compile(r"^[0-9A-Za-z+\-()@._ ]+$")
    STOCK_PATTERN = re.compile(r"^\d{1,7}$")
    MAX_PASSWORD_LENGTH = 64

    @staticmethod
    def _has_control_chars(text) -> bool:
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def _check_text(self, value, field, min_len, max_len):
        text = clean(value)
        if len(text) < min_len:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters (got {len(text)})."
        if self._has_control_chars(text):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_book_id(self, value):
        text = clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_category(self, value):
        if clean(value) == "":
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        if clean(value) == "":
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_tel(self, value):
        text = clean(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_PATTERN.match(text):
            return False, "Contact may only contain digits, letters and + - ( ) @ . _ characters."
        return True, ""

    def validate_date(self, value):
        text = clean(value)
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_PATTERN.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if clean(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
