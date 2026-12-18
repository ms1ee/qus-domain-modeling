"""Input validation rules for user, book, and circulation data."""
import re
from datetime import datetime

from config.settings import MIN_PASSWORD_LENGTH


class Validator:
    """Each validate_* method returns (is_valid, error_message)."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
    TEL_PATTERN = re.compile(r"[0-9A-Za-z+\-@.() ]+")
    DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_PATTERN = re.compile(r"[0-9]+")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _has_control(self, text):
        return bool(self.CONTROL_PATTERN.search(text))

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        text = self._clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not self.NAME_PATTERN.fullmatch(text):
            return False, ("Name may only contain Chinese characters, English letters, "
                           "spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) > 64:
            return False, "Password must be at most 64 characters."
        if self._has_control(raw):
            return False, "Password contains invalid control characters."
        if len(raw) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak. Use at least {MIN_PASSWORD_LENGTH} characters."
        if not re.search(r"[a-z]", raw) or not re.search(r"[A-Z]", raw) or not re.search(r"[0-9]", raw):
            return False, ("Password is too weak. Use uppercase letters, lowercase letters "
                           "and digits.")
        return True, ""

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_PATTERN.fullmatch(text):
            return False, "Contact may only contain digits, letters, spaces and + - @ . ( )."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be 1-30 characters."
        if self._has_control(text):
            return False, "Book title contains invalid characters."
        return True, ""

    def validate_author(self, value):
        text = self._clean(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be 1-20 characters."
        if self._has_control(text):
            return False, "Author contains invalid characters."
        return True, ""

    def validate_category(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.INT_PATTERN.fullmatch(text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Quantity is too large."
        return True, ""


validator = Validator()
