"""Input validation rules shared by the services and the command-line interface.

Every validation method returns a tuple (bool valid, str error_message).
"""
import re
from datetime import datetime

from config.settings import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]{4,28}")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_RE = re.compile(r"\d{1,7}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def _check_length(self, text, min_len, max_len, label):
        if not text:
            return False, f"{label} cannot be empty."
        if self._has_control_chars(text):
            return False, f"{label} contains invalid control characters."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, STUDENT_ID_MIN_LENGTH, STUDENT_ID_MAX_LENGTH, "Student ID")
        if not ok:
            return ok, message
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if self._has_control_chars(text):
            return False, "Password contains invalid control characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 20, "Name")
        if not ok:
            return ok, message
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        ok, message = self._check_length(text, 1, 30, "Contact")
        if not ok:
            return ok, message
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 30, "Book ID")
        if not ok:
            return ok, message
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(self._text(value), 1, 30, "Book title")

    def validate_author(self, value):
        return self._check_length(self._text(value), 1, 20, "Author")

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, 1, 10, "Category")

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, 1, 30, "Publisher")

    def validate_search_keyword(self, value):
        return self._check_length(self._text(value), 1, 30, "Search keyword")

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if not self._text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not self.INT_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number (digits only, up to 7 digits)."
        return True, ""


validator = Validator()
