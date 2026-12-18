"""Input validation helpers used by the command-line interface and the services."""
import re
from datetime import datetime

from config.settings import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-_]+")
    NAME_PATTERN = re.compile(r"[\w .\-']+")
    AUTHOR_PATTERN = re.compile(r"[\w .\-',&]+")
    TEL_PATTERN = re.compile(r"[0-9A-Za-z+\-() @.]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def _check_text(self, value, label, min_len, max_len, required=True, pattern=None):
        text = self._text(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters."
        if not all(ch.isprintable() for ch in text):
            return False, f"{label} contains control characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 letters or digits, no special characters."""
        return self._check_text(value, "Student ID", 1, 20, True, self.STUDENT_ID_PATTERN)

    def validate_password(self, value):
        """Password: 6-32 characters."""
        text = self._text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        """User name: 1-20 characters (Chinese and English letters allowed)."""
        return self._check_text(value, "Name", 1, 20, True, self.NAME_PATTERN)

    def validate_tel(self, value):
        """Optional contact information (phone or e-mail), up to 30 characters."""
        return self._check_text(value, "Contact", 1, 30, False, self.TEL_PATTERN)

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits, hyphen or underscore."""
        return self._check_text(value, "Book ID", 1, 30, True, self.BOOK_ID_PATTERN)

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        return self._check_text(value, "Book title", 1, 30, True, None)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_text(value, "Author", 1, 20, True, self.AUTHOR_PATTERN)

    def validate_category(self, value):
        """Optional category: up to 10 characters."""
        return self._check_text(value, "Category", 1, 10, False, None)

    def validate_publisher(self, value):
        """Optional publisher: up to 30 characters."""
        return self._check_text(value, "Publisher", 1, 30, False, None)

    def validate_date(self, value):
        """Date must use YYYY-MM-DD and be a real calendar date."""
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date (check the month and day)."
        return True, ""

    def validate_stock(self, value):
        """Stock quantity must be a non-negative integer."""
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        if isinstance(value, int):
            if value < 0:
                return False, "Stock quantity must be a non-negative integer."
            return True, ""
        text = self._text(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
