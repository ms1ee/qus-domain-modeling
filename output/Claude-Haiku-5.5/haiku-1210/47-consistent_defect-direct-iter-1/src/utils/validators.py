"""Input validation rules shared by the CLI and the services."""

import re
from datetime import datetime


def _as_text(value):
    if value is None:
        return ""
    return value if isinstance(value, str) else str(value)


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 \-()]{4,28}$")
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
    NAME_EXTRA_CHARS = frozenset(" .-'")

    def validate_student_id(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Student ID cannot be empty."
        if len(text) > 30:
            return False, "Student ID cannot exceed 30 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not all(ch.isalpha() or ch in self.NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_tel(self, value):
        """Optional contact field: phone number or e-mail address."""
        text = _as_text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.PHONE_PATTERN.match(text) or self.EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_date(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if _as_text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' or '.'."
        return True, ""

    def validate_book_name(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if _has_control_chars(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = _as_text(value)
        if text == "":
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if _has_control_chars(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = _as_text(value)
        if text == "":
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if _has_control_chars(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = _as_text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if _has_control_chars(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_stock(self, value):
        text = _as_text(value).strip()
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not text.isdigit():
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Stock quantity cannot exceed 100000."
        return True, ""


validator = Validator()
