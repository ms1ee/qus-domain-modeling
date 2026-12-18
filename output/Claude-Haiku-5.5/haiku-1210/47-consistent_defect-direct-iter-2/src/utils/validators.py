"""Input validation rules. Every check returns (bool valid, str error)."""
import re
from datetime import datetime

_STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9._\-]+")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_STOCK_PATTERN = re.compile(r"\d{1,7}")
_TEL_PATTERN = re.compile(r"[0-9+\-() ]+")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_NAME_EXTRA_CHARS = frozenset(" .-'")


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_length(text, label, min_len, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not all(ch.isalpha() or ch in _NAME_EXTRA_CHARS for ch in text):
            return False, ("Name may only contain letters (Chinese or English), spaces, "
                           "dots, hyphens and apostrophes.")
        return True, ""

    def validate_tel(self, value):
        """Optional contact: empty is accepted; otherwise phone or e-mail format."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if _TEL_PATTERN.fullmatch(text) or _EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not _DATE_PATTERN.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        ok, error = self._check_length(text, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not _BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits, hyphens, dots and underscores."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(self._text(value), "Title", 1, 30)

    def validate_author(self, value):
        return self._check_length(self._text(value), "Author", 1, 20)

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Publisher", 1, 30)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number (up to 7 digits)."
        return True, ""


validator = Validator()
