"""Input validation rules for users, books and circulation data."""
import re
from datetime import datetime

ILLEGAL_CHARS = set('<>{}[]\\|;`$"')
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
TEL_PATTERN = re.compile(
    r"\+?[0-9][0-9 \-()]*|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
STOCK_PATTERN = re.compile(r"\d+")

STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


class Validator:
    """Validates user input. Every method returns (is_valid, error_message)."""

    @staticmethod
    def _has_illegal_chars(value):
        return any(ch in ILLEGAL_CHARS or ord(ch) < 32 for ch in value)

    def _check_text(self, value, label, min_len, max_len, pattern=None, pattern_msg=None):
        text = "" if value is None else str(value)
        if text == "":
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, (f"{label} must be {min_len}-{max_len} characters long "
                           f"(you entered {len(text)}).")
        if self._has_illegal_chars(text):
            return False, f"{label} contains illegal characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_msg or f"{label} has an invalid format."
        return True, ""

    def _check_optional(self, value, label, max_len, pattern=None, pattern_msg=None):
        if value is None or str(value) == "":
            return True, ""
        return self._check_text(value, label, 1, max_len, pattern, pattern_msg)

    def validate_student_id(self, value):
        return self._check_text(
            value, "Student ID", 1, STUDENT_ID_MAX_LENGTH, STUDENT_ID_PATTERN,
            "Student ID may only contain letters and digits (no special characters).")

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(
            value, "Name", 1, 20, NAME_PATTERN,
            "Name may only contain Chinese characters, letters, spaces, dots, apostrophes "
            "and hyphens.")

    def validate_tel(self, value):
        return self._check_optional(
            value, "Contact", 30, TEL_PATTERN,
            "Contact must be a valid phone number or email address.")

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if text == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_book_id(self, value):
        return self._check_text(
            value, "Book ID", 1, 30, BOOK_ID_PATTERN,
            "Book ID may only contain letters, digits and hyphens (ISBN format recommended).")

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_optional(value, "Category", 10)

    def validate_publisher(self, value):
        return self._check_optional(value, "Publisher", 30)

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 100000:
            return False, "Stock quantity is too large (maximum 100000)."
        return True, ""


validator = Validator()
