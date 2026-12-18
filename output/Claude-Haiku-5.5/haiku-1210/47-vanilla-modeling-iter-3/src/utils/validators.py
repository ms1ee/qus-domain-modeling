"""Input validation helpers used by both the CLI and the service layer."""
import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
_NAME = re.compile(r"[^\W\d_][\w .'\-]*")
_CONTACT = re.compile(r"[A-Za-z0-9@.+\-() ]+")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INT = re.compile(r"[0-9]+")


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Field-level validation. Each method returns (valid: bool, error: str)."""

    @staticmethod
    def _check_text(value, label, min_len, max_len, required=True, pattern=None):
        text = "" if value is None else str(value)
        if not text.strip():
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", 1, 20, True, _STUDENT_ID)

    def validate_password(self, value):
        return self._check_text(value, "Password", 6, 32, True)

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20, True, _NAME)

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 1, 30, True, _BOOK_ID)

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30, True)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20, True)

    def validate_category(self, value, required=False):
        return self._check_text(value, "Category", 1, 10, required)

    def validate_publisher(self, value, required=False):
        return self._check_text(value, "Publisher", 1, 30, required)

    def validate_contact(self, value, required=False):
        return self._check_text(value, "Contact", 1, 30, required, _CONTACT)

    def validate_date(self, value, required=True):
        """Validate a YYYY-MM-DD calendar date."""
        text = clean_text(value)
        if not text:
            if required:
                return False, "Date cannot be empty (use YYYY-MM-DD)."
            return True, ""
        if not _DATE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not _INT.fullmatch(text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, "Quantity is too large."
        return True, ""


def parse_non_negative_int(value):
    """Return the integer value of a non-negative integer string, or None."""
    text = clean_text(value)
    if not _INT.fullmatch(text):
        return None
    return int(text)


validator = Validator()
