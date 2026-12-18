"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 32


class Validator:
    """Validation rules for user and book data, and for command-line input."""

    _ALNUM_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    _NAME_PATTERN = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z\s.'\-]*$")
    _BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_./]*$")
    _DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    _PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
    _EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    _INT_PATTERN = re.compile(r"^[0-9]+$")

    @staticmethod
    def _to_text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._to_text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._to_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be 1-20 characters."
        if not self._ALNUM_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 20)
        if not ok:
            return ok, error
        if not self._NAME_PATTERN.match(self._to_text(value)):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        ok, error = self._check_text(value, "Contact", 30)
        if not ok:
            return ok, error
        text = self._to_text(value)
        if self._EMAIL_PATTERN.match(text) or self._PHONE_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, error
        if not self._BOOK_ID_PATTERN.match(self._to_text(value)):
            return False, "Book ID may only contain letters, digits and - _ . /"
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30)

    def validate_date(self, value):
        """Publication date is optional: an empty value is valid.

        A non-empty value must be exact YYYY-MM-DD text naming a real date.
        """
        if value is None:
            return True, ""
        if not isinstance(value, str):
            return False, "Invalid date format. Use YYYY-MM-DD."
        if value == "":
            return True, ""
        if not self._DATE_PATTERN.match(value):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Check the month and day."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._to_text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self._INT_PATTERN.match(text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
