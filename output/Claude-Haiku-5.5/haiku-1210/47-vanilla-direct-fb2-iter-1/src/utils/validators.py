"""Input validation rules for user, book, circulation and file inputs."""
import re
from datetime import datetime


class Validator:
    """Each validate_* method returns (is_valid: bool, error_message: str)."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
    PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\-() ]{4,28}[0-9]")
    EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_PATTERN = re.compile(r"\d{1,9}")
    MAX_STOCK = 999999

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def validate_student_id(self, value):
        text = self._text(value)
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
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or email address."""
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.PHONE_PATTERN.fullmatch(text) or self.EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name cannot exceed 20 characters."
        if self._has_control_chars(text):
            return False, "Author name contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if self._has_control_chars(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_date(self, value):
        """Strict YYYY-MM-DD format plus calendar validity."""
        text = self._text(value)
        if not self.DATE_PATTERN.fullmatch(text):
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

    def parse_int(self, value):
        """Return a non-negative int parsed from value, or None if invalid."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        text = self._text(value)
        if self.INT_PATTERN.fullmatch(text):
            return int(text)
        return None

    def validate_stock(self, value):
        number = self.parse_int(value)
        if number is None:
            return False, "Stock quantity must be a non-negative integer."
        if number > self.MAX_STOCK:
            return False, f"Stock quantity cannot exceed {self.MAX_STOCK}."
        return True, ""

    def validate_keyword(self, value):
        text = self._text(value)
        if not text:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword cannot exceed 30 characters."
        if self._has_control_chars(text):
            return False, "Keyword contains invalid control characters."
        return True, ""

    def validate_file_path(self, value):
        text = self._text(value)
        if not text:
            return False, "File path cannot be empty."
        if self._has_control_chars(text):
            return False, "File path contains invalid control characters."
        return True, ""


validator = Validator()
