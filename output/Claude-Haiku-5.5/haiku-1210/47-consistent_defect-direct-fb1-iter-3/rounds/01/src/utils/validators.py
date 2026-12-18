"""Input validation rules used across the library system."""

import re
from datetime import datetime


class Validator:
    """Each validate_* method returns a tuple (is_valid, error_message)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    INTEGER_RE = re.compile(r"^\d+$")
    FORBIDDEN_RE = re.compile(r"[\x00-\x1f\x7f<>;\"\\`]")

    def _check_text(self, value, label, min_len, max_len, optional=False):
        text = "" if value is None else str(value).strip()
        if not text:
            if optional:
                return True, ""
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if self.FORBIDDEN_RE.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 30:
            return False, "Student ID cannot exceed 30 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots and hyphens."
        return True, ""

    def validate_contact(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, optional=True)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, optional=True)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please enter a valid calendar date."
        return True, ""

    def validate_integer(self, value):
        text = "" if value is None else str(value).strip()
        if not self.INTEGER_RE.match(text):
            return False, "Please enter a non-negative whole number."
        return True, ""

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.INTEGER_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""

    def validate_role(self, value):
        text = "" if value is None else str(value).strip()
        if text in ("0", "1"):
            return True, ""
        return False, "Enter 1 for administrator or 0 for regular user."


validator = Validator()
