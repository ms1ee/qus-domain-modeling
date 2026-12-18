"""Input validation helpers. Each validator returns (is_valid: bool, error_message: str)."""
import re
from datetime import datetime

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\w .\-]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
_CONTACT_RE = re.compile(r"[0-9A-Za-z@.+\-\s()]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUANTITY_RE = re.compile(r"\d{1,9}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _text(value):
    return "" if value is None else str(value).strip()


class Validator:
    """Validation rules for all user-entered data."""

    def has_control_chars(self, value):
        return bool(_CONTROL_RE.search("" if value is None else str(value)))

    def _check_text(self, value, field, max_len, required=True):
        text = _text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if self.has_control_chars(text):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) > 64:
            return False, "Password must be at most 64 characters."
        if self.has_control_chars(raw):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may contain only letters (Chinese or English), digits, spaces, dots and hyphens."
        return True, ""

    def validate_contact(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not _CONTACT_RE.fullmatch(text):
            return False, "Contact may contain only a phone number or e-mail address characters."
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_search_text(self, value):
        return self._check_text(value, "Search text", 100, required=False)

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Check the month and day."
        return True, ""

    def validate_optional_date(self, value):
        if _text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = _text(value)
        if text == "":
            return False, "Quantity cannot be empty."
        if not _QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative integer (up to 9 digits)."
        return True, ""


validator = Validator()
