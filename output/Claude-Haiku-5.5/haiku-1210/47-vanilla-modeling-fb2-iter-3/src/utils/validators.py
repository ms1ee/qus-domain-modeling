"""Input validation rules for users, books and circulation data."""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    TEL_PATTERN = re.compile(r"\+?[0-9A-Za-z .\-()@]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    FORBIDDEN_TEXT_PATTERN = re.compile(r"[\x00-\x1f\x7f<>]")
    INTEGER_PATTERN = re.compile(r"\d+")

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def _check_length(self, text: str, field: str, min_len: int, max_len: int) -> tuple[bool, str]:
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if self.FORBIDDEN_TEXT_PATTERN.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value) -> tuple[bool, str]:
        raw = "" if value is None else str(value)
        if not raw:
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_book_id(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value) -> tuple[bool, str]:
        return self._check_length(self._text(value), "Book title", 1, 30)

    def validate_author(self, value) -> tuple[bool, str]:
        return self._check_length(self._text(value), "Author", 1, 20)

    def validate_category(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Category", 1, 10)

    def validate_publisher(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Publisher", 1, 30)

    def validate_tel(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.TEL_PATTERN.fullmatch(text):
            return False, "Contact information must be a valid phone number or email address."
        return True, ""

    def validate_date(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return False, "Date is required (format YYYY-MM-DD)."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"Invalid date: '{text}' does not exist."
        return True, ""

    def validate_publish_time(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value) -> tuple[bool, str]:
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.INTEGER_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
