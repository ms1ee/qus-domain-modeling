"""Input validation rules shared by the command-line interface and the services.

Every validator returns a tuple (is_valid: bool, error_message: str).
"""
import re
from datetime import datetime


class Validator:
    """Validation rules for user and book data."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ()]*$")
    EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_RE = re.compile(r"^\d{1,6}$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, min_len, max_len):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self.STUDENT_ID_RE.match(self._text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters."
        if len(raw) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.match(self._text(value)):
            return False, "Name may only contain Chinese or English letters, spaces and . ' -"
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address (1-30 characters)."""
        text = self._text(value)
        if text == "":
            return True, ""
        ok, msg = self._check_text(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if self.EMAIL_RE.match(text) or self.PHONE_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_RE.match(self._text(value)):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        """Optional category (1-10 characters)."""
        if self._text(value) == "":
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Optional publisher (1-30 characters)."""
        if self._text(value) == "":
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Date in YYYY-MM-DD format that is also a valid calendar date."""
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        """Non-negative whole number used for stock quantities."""
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""


validator = Validator()
