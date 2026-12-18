"""Input validation for user and book data and command-line input."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT


class Validator:
    """Validates user-supplied values. Every check returns (valid, error_message)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*")
    NAME_RE = re.compile(r"[\w .'\-]+")
    TEL_RE = re.compile(r"[\w +().@\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
    INT_RE = re.compile(r"\d+", re.ASCII)
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def clean(value):
        """Convert a value to a stripped string ('' for None)."""
        return "" if value is None else str(value).strip()

    def validate_text(self, value, label, min_len=1, max_len=30):
        text = self.clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters (you entered {len(text)})."
        return True, ""

    def validate_optional_text(self, value, label, max_len=30):
        if not self.clean(value):
            return True, ""
        return self.validate_text(value, label, 1, max_len)

    def validate_student_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID must be 1-20 letters or digits, with no spaces or special characters."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if self.CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self.validate_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(self.clean(value)):
            return False, "Name may contain only letters (English or Chinese), digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self.clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if self.CONTROL_RE.search(text) or not self.TEL_RE.fullmatch(text):
            return False, "Contact may contain only letters, digits, spaces and + - ( ) @ . characters."
        return True, ""

    def validate_book_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_date(self, value):
        text = self.clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_optional_date(self, value):
        if not self.clean(value):
            return True, ""
        return self.validate_date(value)

    def parse_non_negative_int(self, value):
        """Return the value as a non-negative int, or None if it is not one."""
        text = self.clean(value)
        if not self.INT_RE.fullmatch(text):
            return None
        return int(text)

    def validate_non_negative_int(self, value):
        if self.parse_non_negative_int(value) is None:
            return False, "Please enter a non-negative whole number."
        return True, ""


validator = Validator()
