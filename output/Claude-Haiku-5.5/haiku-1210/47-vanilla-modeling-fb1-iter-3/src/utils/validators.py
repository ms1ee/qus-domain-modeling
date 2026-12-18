"""Input validation. Every validator returns (is_valid: bool, error_message: str)."""
import re
from datetime import datetime


def to_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]+$")
    TEL_RE = re.compile(r"^(\+?\d[\d\- ]{4,28}\d|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_RE = re.compile(r"^\d{1,7}$")

    @staticmethod
    def _length(text, label, min_len, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = to_text(value)
        ok, msg = self._length(text, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        text = to_text(value)
        ok, msg = self._length(text, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, '.', '-' or apostrophes."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or email address."""
        text = to_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not self.TEL_RE.match(text):
            return False, "Contact must be a phone number (digits, spaces, '-', optional leading '+') or an email address."
        return True, ""

    def validate_book_id(self, value):
        text = to_text(value)
        ok, msg = self._length(text, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.' (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._length(to_text(value), "Book title", 1, 30)

    def validate_author(self, value):
        return self._length(to_text(value), "Author", 1, 20)

    def validate_category(self, value):
        text = to_text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = to_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_date(self, value):
        """Strict YYYY-MM-DD validation including calendar validity."""
        text = to_text(value)
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not to_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = to_text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
