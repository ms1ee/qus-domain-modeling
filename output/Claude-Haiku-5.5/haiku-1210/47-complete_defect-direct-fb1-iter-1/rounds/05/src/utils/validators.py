"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

MAX_INPUT_LENGTH = 200


class Validator:
    """Format and business-rule validators for user input."""

    _CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
    _STUDENT_ID = re.compile(r"^[A-Za-z0-9]+$")
    _DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    _EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    _PHONE = re.compile(r"^\+?[0-9][0-9 \-()]{4,28}$")
    _PERSON_NAME = re.compile(r"^[^\W\d_][\w .'\-]*$")
    _BOOK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, text, field, min_len, max_len):
        if self._CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        ok, msg = self._check_text(text, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self._STUDENT_ID.match(text):
            return False, "Student ID can only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if self._CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, msg = self._check_text(text, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self._PERSON_NAME.match(text):
            return False, "Name may only contain letters (any language), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        ok, msg = self._check_text(text, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self._BOOK_ID.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(self._text(value), "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(self._text(value), "Author", 1, 20)

    def validate_category(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        return self._check_text(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        return self._check_text(text, "Publisher", 1, 30)

    def validate_contact(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        ok, msg = self._check_text(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if self._EMAIL.match(text) or self._PHONE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self._DATE.match(text):
            return False, "Invalid date format. Please use YYYY-MM-DD (e.g. 2024-01-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, field="Value"):
        text = self._text(value)
        if text == "":
            return False, f"{field} cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, f"{field} must be a whole number."
        if number < 0:
            return False, f"{field} must not be negative."
        return True, ""

    def validate_admin_flag(self, value):
        if self._text(value) in ("0", "1"):
            return True, ""
        return False, "Administrator flag must be 0 (regular user) or 1 (administrator)."


validator = Validator()
