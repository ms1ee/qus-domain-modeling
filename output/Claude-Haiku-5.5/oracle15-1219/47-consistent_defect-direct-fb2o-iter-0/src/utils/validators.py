"""Input validation rules shared by the menus and services."""
import re
from datetime import datetime


class Validator:
    """Validates user input. Each method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    NAME_RE = re.compile(r"^[\w .'\-]+$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{4,28}$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f<>;]")

    @staticmethod
    def _text(value):
        if value is None:
            return ""
        return str(value).strip()

    def is_empty(self, value):
        """True when the value is None or only whitespace."""
        return self._text(value) == ""

    def _check_length(self, value, label, min_len, max_len):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters."
        return True, ""

    def _check_safe(self, value, label):
        if self.UNSAFE_RE.search(self._text(value)):
            return False, f"{label} contains illegal characters."
        return True, ""

    def _check_optional(self, value, label, max_len):
        if self.is_empty(value):
            return True, ""
        return self._check_length(value, label, 1, max_len)

    def validate_student_id(self, value):
        ok, error = self._check_length(value, "Student ID", 1, 20)
        if not ok:
            return False, error
        if not self.STUDENT_ID_RE.match(self._text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password: cannot be empty (or only spaces), 6-40 characters."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_length(value, "Name", 1, 20)
        if not ok:
            return False, error
        if not self.NAME_RE.match(self._text(value)):
            return False, "Name may only contain letters, digits, spaces and . ' -"
        return True, ""

    def validate_book_name(self, value):
        ok, error = self._check_length(value, "Book title", 1, 30)
        if not ok:
            return False, error
        return self._check_safe(value, "Book title")

    def validate_book_id(self, value):
        ok, error = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return False, error
        if not self.BOOK_ID_RE.match(self._text(value)):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_author(self, value):
        ok, error = self._check_length(value, "Author", 1, 20)
        if not ok:
            return False, error
        return self._check_safe(value, "Author")

    def validate_category(self, value):
        ok, error = self._check_optional(value, "Category", 10)
        if not ok:
            return False, error
        return self._check_safe(value, "Category")

    def validate_publisher(self, value):
        ok, error = self._check_optional(value, "Publisher", 30)
        if not ok:
            return False, error
        return self._check_safe(value, "Publisher")

    def validate_tel(self, value):
        ok, error = self._check_optional(value, "Contact", 30)
        if not ok or self.is_empty(value):
            return ok, error
        text = self._text(value)
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty (expected YYYY-MM-DD)."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        if self.is_empty(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not text:
            return False, "Value cannot be empty; enter a non-negative whole number."
        try:
            number = int(text)
        except ValueError:
            return False, "Value must be a whole number."
        if number < 0:
            return False, "Value cannot be negative."
        return True, ""


validator = Validator()
