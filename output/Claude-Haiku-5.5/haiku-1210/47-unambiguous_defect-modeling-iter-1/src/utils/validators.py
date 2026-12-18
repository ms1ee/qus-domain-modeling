"""Input validation rules for users, books, dates and numbers."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[^\W\d_][\w .'\-]*$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
    MAX_NUMBER = 1000000000

    def _check_text(self, value, label, min_len, max_len, pattern=None):
        if value is None or not str(value).strip():
            return False, f"{label} cannot be empty."
        text = str(value).strip()
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self.CONTROL_PATTERN.search(text):
            return False, f"{label} contains illegal control characters."
        if pattern is not None and not pattern.match(text):
            return False, f"{label} contains illegal or special characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", 4, 20, self.STUDENT_ID_PATTERN)

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if self.CONTROL_PATTERN.search(value):
            return False, "Password contains illegal control characters."
        if len(value) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(value) > 20:
            return False, "Password is too long (maximum 20 characters)."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20, self.NAME_PATTERN)

    def validate_tel(self, value):
        """Contact information is optional; when provided it must be a phone or email."""
        if value is None or not str(value).strip():
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if self.CONTROL_PATTERN.search(text):
            return False, "Contact information contains illegal control characters."
        if self.PHONE_PATTERN.match(text) or self.EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 1, 30, self.BOOK_ID_PATTERN)

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        if value is None or not str(value).strip():
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        if value is None or not str(value).strip():
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date that exists in the calendar."""
        if value is None or not str(value).strip():
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_publish_time(self, value):
        if value is None or not str(value).strip():
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        if value is None or not str(value).strip():
            return False, "Quantity cannot be empty."
        try:
            number = int(str(value).strip())
        except ValueError:
            return False, "Quantity must be a whole number."
        if number < 0:
            return False, "Quantity cannot be negative."
        if number > self.MAX_NUMBER:
            return False, "Quantity is too large."
        return True, ""


validator = Validator()
