"""Input validation rules shared by the command-line interface and the services.

Every validation method returns a tuple ``(is_valid, error_message)``.
"""
import re
from datetime import datetime


class Validator:
    """Collection of validation rules for user and book data."""

    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-_.]+$")
    PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ()]{4,28}[0-9]$")
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    QUANTITY_PATTERN = re.compile(r"^\d{1,9}$")
    NAME_EXTRA_CHARS = " .-'\u00b7"

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def _validate_text(self, value, label, max_length, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_length:
            return False, f"{label} must not exceed {max_length} characters."
        if self._has_control_chars(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    # ----- user data -------------------------------------------------------
    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must not exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password must not exceed 40 characters."
        if self._has_control_chars(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = self._clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must not exceed 20 characters."
        if not all(ch.isalpha() or ch in self.NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (English or Chinese), spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; when given it must be a phone number or e-mail."""
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if self.PHONE_PATTERN.match(text) or self.EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    # ----- book data -------------------------------------------------------
    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._validate_text(value, "Title", 30, required=True)

    def validate_author(self, value):
        return self._validate_text(value, "Author", 20, required=True)

    def validate_category(self, value):
        return self._validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._validate_text(value, "Publisher", 30, required=False)

    # ----- dates and quantities -------------------------------------------
    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_quantity(self, value):
        text = self._clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.QUANTITY_PATTERN.match(text):
            return False, "Quantity must be a non-negative integer."
        return True, ""

    def parse_quantity(self, value):
        """Return the value as an int if it is a valid quantity, otherwise None."""
        ok, _ = self.validate_quantity(value)
        return int(self._clean(value)) if ok else None


validator = Validator()
