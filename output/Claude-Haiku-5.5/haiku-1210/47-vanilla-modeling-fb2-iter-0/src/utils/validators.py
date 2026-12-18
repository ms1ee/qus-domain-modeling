"""Input validation rules. Every validate_* method returns (bool valid, str error)."""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, STUDENT_ID_MAX_LENGTH


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    TEL_PATTERN = re.compile(r"[0-9A-Za-z+\-\s().@_]+")
    NAME_EXTRA_CHARS = " .'-"

    @staticmethod
    def _is_blank(value):
        return value is None or str(value).strip() == ""

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def validate_student_id(self, value):
        if self._is_blank(value):
            return False, "Student ID cannot be empty."
        text = str(value).strip()
        if len(text) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID cannot exceed {STUDENT_ID_MAX_LENGTH} characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or symbols)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        if self._has_control_chars(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        if self._is_blank(value):
            return False, "Name cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if any(not (ch.isalpha() or ch in self.NAME_EXTRA_CHARS) for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        if self._is_blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.TEL_PATTERN.fullmatch(text):
            return False, "Contact may only contain digits, letters and phone/email symbols."
        return True, ""

    def validate_date(self, value):
        if self._is_blank(value):
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the month and day."
        return True, ""

    def validate_book_id(self, value):
        if self._is_blank(value):
            return False, "Book ID cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_name(self, value):
        if self._is_blank(value):
            return False, "Book title cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        if self._is_blank(value):
            return False, "Author cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if self._has_control_chars(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        if self._is_blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if self._has_control_chars(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        if self._is_blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def to_non_negative_int(self, value):
        """Convert value to a non-negative int, or return None if impossible."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        if isinstance(value, str):
            text = value.strip()
            if text.isdigit():
                return int(text)
        return None

    def validate_stock(self, value):
        if self.to_non_negative_int(value) is None:
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
