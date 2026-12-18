"""Input validation rules for users, books, circulation and console input."""
import re
from datetime import datetime


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\w\s.\-']+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    PHONE_RE = re.compile(r"\+?\d[\d\- ]*\d")
    EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_RE = re.compile(r"\d+")

    @staticmethod
    def _has_control_chars(text):
        return any(not ch.isprintable() for ch in text)

    def _required(self, value, label, max_len, pattern=None, pattern_msg=None):
        if value is None or str(value).strip() == "":
            return False, f"{label} cannot be empty."
        text = str(value).strip()
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self._has_control_chars(text):
            return False, f"{label} contains illegal control characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_msg or f"{label} contains invalid characters."
        return True, ""

    def _optional(self, value, label, max_len, pattern=None, pattern_msg=None):
        if value is None or str(value).strip() == "":
            return True, ""
        return self._required(value, label, max_len, pattern, pattern_msg)

    def validate_student_id(self, value):
        return self._required(
            value, "Student ID", 20, self.STUDENT_ID_RE,
            "Student ID may only contain letters and digits.",
        )

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if len(value) > 50:
            return False, "Password must be at most 50 characters."
        if self._has_control_chars(value):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        return self._required(
            value, "Name", 20, self.NAME_RE,
            "Name may only contain letters, digits, spaces, dots, hyphens or apostrophes.",
        )

    def validate_tel(self, value):
        if value is None or str(value).strip() == "":
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if self._has_control_chars(text):
            return False, "Contact contains illegal control characters."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_date(self, value):
        if value is None or str(value).strip() == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_optional_date(self, value):
        if value is None or str(value).strip() == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        return self._required(
            value, "Book ID", 30, self.BOOK_ID_RE,
            "Book ID may only contain letters, digits and hyphens.",
        )

    def validate_book_name(self, value):
        return self._required(value, "Title", 30)

    def validate_author(self, value):
        return self._required(value, "Author", 20)

    def validate_category(self, value):
        return self._optional(value, "Category", 10)

    def validate_publisher(self, value):
        return self._optional(value, "Publisher", 30)

    def validate_non_negative_int(self, value):
        if value is None or str(value).strip() == "":
            return False, "Stock quantity is required."
        text = str(value).strip()
        if not self.INT_RE.fullmatch(text) or len(text) > 9:
            return False, "Stock quantity must be a non-negative integer."
        return True, ""

    def validate_search_text(self, value):
        return self._required(value, "Search keyword", 30)

    def validate_file_path(self, value):
        return self._required(value, "File path", 260)


validator = Validator()
