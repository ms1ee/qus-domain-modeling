"""Input validation rules for user-supplied data."""
import re
from datetime import datetime


class Validator:
    """Each validate_* method returns a tuple (is_valid: bool, error_message: str)."""

    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 for ch in text)

    def validate_student_id(self, value):
        text = self._text(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        text = self._text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self._NAME_RE.fullmatch(text):
            return False, "Name may contain only letters (English or Chinese), spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_date(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self._DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: the date does not exist."
        return True, ""

    def validate_publish_time(self, value):
        if not self._text(value).strip():
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self._BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Book title contains illegal control characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name cannot exceed 20 characters."
        if self._has_control_chars(text):
            return False, "Author name contains illegal control characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self._EMAIL_RE.fullmatch(text) or self._PHONE_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        if isinstance(value, int):
            number = value
        else:
            text = self._text(value).strip()
            if not re.fullmatch(r"\d+", text):
                return False, "Stock quantity must be a non-negative integer."
            number = int(text)
        if number < 0 or number > 1000000:
            return False, "Stock quantity must be between 0 and 1000000."
        return True, ""


validator = Validator()
