"""Input validation rules shared by the services and the command-line interface."""

import datetime
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_TEXT_RE = re.compile(r"[\u4e00-\u9fffA-Za-z0-9 .,:;'&()!?#/\-]+")
_TEL_RE = re.compile(r"[A-Za-z0-9@+.\-() ]+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_QTY_RE = re.compile(r"[0-9]+")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def clean_text(value):
    """Return the stripped string form of a value, or None when it is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class Validator:
    """Validation rules. Every method returns (is_valid, error_message)."""

    @staticmethod
    def _check_required(value, label, max_len, pattern):
        text = clean_text(value)
        if text is None:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if not pattern.fullmatch(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    @staticmethod
    def _check_optional(value, label, max_len, pattern):
        if clean_text(value) is None:
            return True, ""
        return Validator._check_required(value, label, max_len, pattern)

    def validate_student_id(self, value):
        """Student ID: 1-20 letters or digits."""
        return self._check_required(value, "Student ID", 20, _STUDENT_ID_RE)

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese or English letters."""
        return self._check_required(value, "Name", 20, _NAME_RE)

    def validate_password(self, value):
        """Password: 6-40 characters, not empty or whitespace-only."""
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if _CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits, and hyphens (ISBN style)."""
        return self._check_required(value, "Book ID", 30, _BOOK_ID_RE)

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        return self._check_required(value, "Book title", 30, _TEXT_RE)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_required(value, "Author", 20, _TEXT_RE)

    def validate_category(self, value):
        """Category: optional, 1-10 characters."""
        return self._check_optional(value, "Category", 10, _TEXT_RE)

    def validate_publisher(self, value):
        """Publisher: optional, 1-30 characters."""
        return self._check_optional(value, "Publisher", 30, _TEXT_RE)

    def validate_tel(self, value):
        """Contact: optional, 1-30 characters, phone or email style."""
        return self._check_optional(value, "Contact", 30, _TEL_RE)

    def validate_date(self, value):
        """Date: required, YYYY-MM-DD, must be a real calendar date."""
        text = clean_text(value)
        if text is None:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        """Date: optional; when provided it must be a valid YYYY-MM-DD date."""
        if clean_text(value) is None:
            return True, ""
        return self.validate_date(value)

    def validate_quantity(self, value):
        """Quantity: non-negative integer."""
        text = clean_text(value)
        if text is None:
            return False, "Stock quantity cannot be empty."
        if not _QTY_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, "Stock quantity is too large."
        return True, ""

    def validate_search_keyword(self, value):
        """Search keyword: 1-30 characters without control characters."""
        text = clean_text(value)
        if text is None:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword must be at most 30 characters."
        if _CONTROL_RE.search(text):
            return False, "Keyword contains illegal characters."
        return True, ""


validator = Validator()
