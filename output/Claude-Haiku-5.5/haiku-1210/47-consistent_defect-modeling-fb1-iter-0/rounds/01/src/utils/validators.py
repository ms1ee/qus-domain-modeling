"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

from config.settings import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH

FORBIDDEN_PATTERN = re.compile(r"[<>;'\"\\`]|[\x00-\x1f\x7f]")
MAX_STUDENT_ID_LENGTH = 30


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .\-]*$")
    TEL_PATTERN = re.compile(r"^(\+?\d[\d \-()]*|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    QUANTITY_PATTERN = re.compile(r"^\d{1,9}$")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > MAX_STUDENT_ID_LENGTH:
            return False, f"Student ID cannot exceed {MAX_STUDENT_ID_LENGTH} characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password cannot exceed {MAX_PASSWORD_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.match(text):
            return False, "Name may only contain Chinese/English letters, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not self.TEL_PATTERN.match(text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_text(self, value, field, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if FORBIDDEN_PATTERN.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_book_id(self, value):
        return self.validate_text(value, "Book ID", 30)

    def validate_book_name(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = self._text(value)
        if not self.DATE_PATTERN.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not self.QUANTITY_PATTERN.match(text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
