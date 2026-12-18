"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

_BAD_CHARS = set("<>;{}|\\`")


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_bad_chars(text):
        return any(ch in _BAD_CHARS or ord(ch) < 32 for ch in text)

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not re.fullmatch(r"[\w .'\-]+", text):
            return False, "Name may contain only letters, digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not re.fullmatch(r"[\w +().\-@]+", text):
            return False, "Contact may only contain a phone number or an email address."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not re.fullmatch(r"[\w.\-]+", text):
            return False, "Book ID may contain only letters, digits, hyphens, dots and underscores."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self._has_bad_chars(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if self._has_bad_chars(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if self._has_bad_chars(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if self._has_bad_chars(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please enter a valid date."
        return True, ""

    def validate_quantity(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d{1,7}", text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""

    def to_int(self, value):
        """Convert a previously validated quantity to int."""
        return int(self._text(value))


validator = Validator()
