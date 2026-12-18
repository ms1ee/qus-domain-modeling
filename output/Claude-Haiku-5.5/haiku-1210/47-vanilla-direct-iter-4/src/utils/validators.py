"""Input validation rules shared by services and the command-line interface.

Every validation method returns a tuple (is_valid, error_message).
"""
import datetime
import re


def clean_text(value):
    """Convert a value to a stripped string. None becomes an empty string."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Validation helpers for user, book and circulation data."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\-() ]*")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    STOCK_PATTERN = re.compile(r"\d+")

    @staticmethod
    def _check_length(text, field, min_len, max_len):
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        ok, msg = self._check_length(text, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_PATTERN.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if self.EMAIL_PATTERN.fullmatch(text) or self.PHONE_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        ok, msg = self._check_length(text, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(clean_text(value), "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_length(clean_text(value), "Author", 1, 20)

    def validate_category(self, value):
        return self._check_length(clean_text(value), "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_length(clean_text(value), "Publisher", 1, 30)

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        text = clean_text(value)
        if not self.STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
