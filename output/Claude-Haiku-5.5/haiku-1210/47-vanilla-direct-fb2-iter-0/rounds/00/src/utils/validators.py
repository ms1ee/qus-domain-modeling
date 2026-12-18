"""Input validation rules for users, books, dates and numbers.

Every validation method returns a tuple (is_valid: bool, error_message: str).
The error message is empty when the value is valid.
"""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{1,20}$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    CONTACT_PATTERN = re.compile(r"^[A-Za-z0-9+\-@._() ]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    INT_PATTERN = re.compile(r"^\d+$")

    @staticmethod
    def _clean(value):
        if value is None:
            return ""
        return str(value).strip()

    def _check_length(self, value, field, min_len, max_len):
        text = self._clean(value)
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters long."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must not exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not self.NAME_PATTERN.match(self._clean(value)):
            return False, "Name may only contain Chinese characters, English letters, spaces, '.', ''' and '-'."
        return True, ""

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if len(value) < 6:
            return False, "Password must be at least 6 characters long."
        if len(value) > 32:
            return False, "Password must not exceed 32 characters."
        return True, ""

    def validate_contact(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        ok, error = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, error
        if not self.CONTACT_PATTERN.match(text):
            return False, "Contact may only contain letters, digits and + - @ . ( ) characters."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value):
        if not self._clean(value):
            return True, ""
        return self._check_length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        if not self._clean(value):
            return True, ""
        return self._check_length(value, "Publisher", 1, 30)

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this date does not exist."
        return True, ""

    def validate_stock(self, value):
        text = self._clean(value)
        if not self.INT_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Stock quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
