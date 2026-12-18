"""Input validation rules for the library system."""

import datetime
import re

_FORBIDDEN_CHARS = set('<>{}[]\\;|"`')


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{4,10}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    STOCK_RE = re.compile(r"\d{1,7}")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_HINT = "Use the YYYY-MM-DD date format (e.g. 2024-01-31)."

    @staticmethod
    def _text(value) -> str:
        if value is None:
            return ""
        if isinstance(value, (datetime.date, datetime.datetime)):
            return value.date().isoformat() if isinstance(value, datetime.datetime) else value.isoformat()
        return str(value).strip()

    @staticmethod
    def _has_invalid_chars(text: str) -> bool:
        return any(ord(ch) < 32 or ch in _FORBIDDEN_CHARS for ch in text)

    def validate_text(self, value, field, max_len, required=True):
        """Generic free-text check: non-empty (if required), length limit, no unsafe symbols."""
        text = self._text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} is too long (maximum {max_len} characters)."
        if self._has_invalid_chars(text):
            return False, f"{field} contains invalid characters (e.g. < > ; | \" ` or control characters)."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (maximum 10 characters)."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if not str(value).strip():
            return False, "Password cannot consist of spaces only."
        if len(value) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(value) > 32:
            return False, "Password is too long (maximum 32 characters)."
        return True, ""

    def validate_name(self, value):
        return self.validate_text(value, "Name", 20)

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact is too long (maximum 30 characters)."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_search_term(self, value):
        return self.validate_text(value, "Search keyword", 30)

    def validate_date(self, value):
        """Validate a standard YYYY-MM-DD date that exists in the calendar."""
        text = self._text(value)
        if not text:
            return False, f"Date format error: the date cannot be empty. {self.DATE_HINT}"
        if not self.DATE_RE.fullmatch(text):
            return False, f"Invalid date format: '{text}'. {self.DATE_HINT}"
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"Invalid date value: '{text}' is not a real calendar date. {self.DATE_HINT}"
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer (max 7 digits)."
        return True, ""


validator = Validator()
