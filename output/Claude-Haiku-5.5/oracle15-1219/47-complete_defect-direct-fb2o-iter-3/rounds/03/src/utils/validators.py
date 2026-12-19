"""Input validation rules. Every method returns (is_valid, error_message)."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT


class Validator:
    """Validates user input before it reaches the services."""

    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\w .'\-]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    CONTACT_PATTERN = re.compile(r"^[\w@.+\-() ]+$")
    SAFE_TEXT_PATTERN = re.compile(r"^[^\x00-\x1f\x7f<>]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    MIN_PASSWORD_LENGTH = 6
    MAX_PASSWORD_LENGTH = 64
    MAX_STOCK = 1000000

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, field, max_len, pattern=None):
        text = self._text(value)
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if pattern is not None and not pattern.match(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def _check_optional(self, value, field, max_len, pattern=None):
        if self._text(value) == "":
            return True, ""
        return self._check_text(value, field, max_len, pattern)

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", 20, self.STUDENT_ID_PATTERN)

    def validate_password(self, value):
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: use at least {self.MIN_PASSWORD_LENGTH} characters."
        if not re.search(r"[A-Za-z]", text) or not re.search(r"\d", text):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 20, self.NAME_PATTERN)

    def validate_contact(self, value):
        return self._check_optional(value, "Contact", 30, self.CONTACT_PATTERN)

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 30, self.BOOK_ID_PATTERN)

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30, self.SAFE_TEXT_PATTERN)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20, self.SAFE_TEXT_PATTERN)

    def validate_category(self, value):
        return self._check_optional(value, "Category", 10, self.SAFE_TEXT_PATTERN)

    def validate_publisher(self, value):
        return self._check_optional(value, "Publisher", 30, self.SAFE_TEXT_PATTERN)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid calendar date. Use YYYY-MM-DD."
        return True, ""

    def validate_publish_time(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > self.MAX_STOCK:
            return False, f"Stock quantity must not exceed {self.MAX_STOCK}."
        return True, ""


validator = Validator()
