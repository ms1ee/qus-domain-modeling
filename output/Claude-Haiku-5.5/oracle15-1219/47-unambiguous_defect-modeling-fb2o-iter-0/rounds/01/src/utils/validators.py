"""Input validation helpers used by services and the command-line interface.

Every validator returns a tuple (bool valid, str error). The error text is empty when valid.
"""
import re
from datetime import datetime

from config.settings import (
    PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN,
    STUDENT_ID_MAX_LEN,
    STUDENT_ID_MIN_LEN,
)

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
NAME_RE = re.compile(r"^\w[\w .'\-]*$")
BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
TEXT_RE = re.compile(r"^\w[\w\s.,:;!?'()&/\-]*$")
TEL_RE = re.compile(r"^(\+?\d[\d\s\-()]*\d|[\w.+\-]+@[\w\-]+(\.[\w\-]+)+)$")
STOCK_RE = re.compile(r"^\d{1,6}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Validator:
    """Collection of field validators."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check(text, label, min_len, max_len, pattern):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if CONTROL_CHARS_RE.search(text):
            return False, f"{label} contains control characters."
        if not pattern.match(text):
            return False, f"{label} contains invalid characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 4-12 letters or digits, not empty."""
        text = self._clean(value)
        return self._check(text, "Student ID", STUDENT_ID_MIN_LEN, STUDENT_ID_MAX_LEN, STUDENT_ID_RE)

    def validate_password(self, value):
        """Password: 6-32 characters, not empty, no control characters."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LEN or len(text) > PASSWORD_MAX_LEN:
            return False, f"Password must be {PASSWORD_MIN_LEN}-{PASSWORD_MAX_LEN} characters long."
        if CONTROL_CHARS_RE.search(text):
            return False, "Password contains control characters."
        return True, ""

    def validate_name(self, value):
        """Name: 1-20 characters, letters (Chinese or English), spaces, dots, hyphens, apostrophes."""
        text = self._clean(value)
        return self._check(text, "Name", 1, 20, NAME_RE)

    def validate_tel(self, value):
        """Contact information: optional, 1-30 characters, phone number or e-mail address."""
        text = self._clean(value)
        if not text:
            return True, ""
        return self._check(text, "Contact", 1, 30, TEL_RE)

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits and hyphens (ISBN format recommended)."""
        text = self._clean(value)
        return self._check(text, "Book ID", 1, 30, BOOK_ID_RE)

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        text = self._clean(value)
        return self._check(text, "Book title", 1, 30, TEXT_RE)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        text = self._clean(value)
        return self._check(text, "Author", 1, 20, TEXT_RE)

    def validate_category(self, value):
        """Category: optional, 1-10 characters."""
        text = self._clean(value)
        if not text:
            return True, ""
        return self._check(text, "Category", 1, 10, TEXT_RE)

    def validate_publisher(self, value):
        """Publisher: optional, 1-30 characters."""
        text = self._clean(value)
        if not text:
            return True, ""
        return self._check(text, "Publisher", 1, 30, TEXT_RE)

    def validate_date(self, value):
        """Date: required, YYYY-MM-DD, must be a real calendar date."""
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        """Date: optional; when provided it must be a valid YYYY-MM-DD date."""
        text = self._clean(value)
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value):
        """Stock quantity: non-negative integer with at most 6 digits."""
        text = self._clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""


validator = Validator()
