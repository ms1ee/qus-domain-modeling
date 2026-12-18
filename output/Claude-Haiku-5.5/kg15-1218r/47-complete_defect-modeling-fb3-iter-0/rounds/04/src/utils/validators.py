"""Input validation rules used by the command-line interface and the services."""
import re
from datetime import datetime

MAX_INPUT_LENGTH = 200
MIN_PASSWORD_LENGTH = 8


def normalize(value):
    """Return the value as a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Format and business-rule validation for user-supplied data."""

    _CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
    _STUDENT_ID = re.compile(r"^[A-Za-z0-9]+$")
    _NAME = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*$")
    _TEL = re.compile(r"^\+?[0-9A-Za-z@.\-() ]+$")
    _BOOK_ID = re.compile(r"^[A-Za-z0-9\-]+$")
    _DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    _DIGITS = re.compile(r"^\d+$")

    def _text(self, value, field, min_len, max_len, required=True):
        text = normalize(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len} to {max_len} characters long."
        if self._CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def _pattern(self, value, pattern, message):
        if not pattern.match(normalize(value)):
            return False, message
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._text(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        return self._pattern(value, self._STUDENT_ID, "Student ID may only contain letters and digits.")

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot consist only of whitespace."
        if len(text) > 64:
            return False, "Password must be at most 64 characters long."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters long."
        if not (re.search(r"[A-Z]", text) and re.search(r"[a-z]", text) and re.search(r"[0-9]", text)):
            return False, "Password is too weak: it must contain uppercase letters, lowercase letters and digits."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        return self._pattern(value, self._NAME, "Name may only contain Chinese or English letters, spaces, dots and hyphens.")

    def validate_tel(self, value, required=False):
        ok, msg = self._text(value, "Contact", 1, 30, required=required)
        if not ok or not normalize(value):
            return ok, msg
        return self._pattern(value, self._TEL, "Contact may only contain phone digits or e-mail characters.")

    def validate_book_id(self, value):
        ok, msg = self._text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        return self._pattern(value, self._BOOK_ID, "Book ID may only contain letters, digits and hyphens.")

    def validate_book_name(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value, required=False):
        return self._text(value, "Category", 1, 10, required=required)

    def validate_publisher(self, value, required=False):
        return self._text(value, "Publisher", 1, 30, required=required)

    def validate_date(self, value, required=True):
        text = normalize(value)
        if not text:
            if required:
                return False, "Date cannot be empty. Use the format YYYY-MM-DD."
            return True, ""
        if not self._DATE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_non_negative_int(self, value, field="Quantity"):
        text = normalize(value)
        if not text:
            return False, f"{field} cannot be empty."
        if not self._DIGITS.match(text):
            return False, f"{field} must be a non-negative whole number."
        if len(text) > 9:
            return False, f"{field} is too large."
        return True, ""


validator = Validator()
