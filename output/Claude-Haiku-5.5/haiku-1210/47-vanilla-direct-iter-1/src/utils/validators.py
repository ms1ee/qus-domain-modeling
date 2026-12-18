"""Input validation rules shared by the command-line interface and the services.

Every validator returns a tuple (is_valid: bool, error_message: str).
"""
import re
from datetime import datetime

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\w .\-·]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9_.\-]+")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?[0-9][0-9 \-]{4,28}[0-9]")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STOCK_RE = re.compile(r"[0-9]{1,9}")
_ILLEGAL_CHARS = frozenset('<>\\;{}|"`')


class Validator:
    """Field-level validation rules."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_length(text, field, max_len, required=True):
        if text == "":
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if any(ord(ch) < 32 or ch in _ILLEGAL_CHARS for ch in text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if text == "":
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be 1-20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password must be at most 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, err = self._check_length(text, "Name", 20)
        if not ok:
            return ok, err
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain letters (Chinese or English), digits, spaces, dots and hyphens."
        return True, ""

    def validate_contact(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _EMAIL_RE.fullmatch(text) or _PHONE_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        ok, err = self._check_length(text, "Book ID", 30)
        if not ok:
            return ok, err
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(self._text(value), "Book title", 30)

    def validate_author(self, value):
        return self._check_length(self._text(value), "Author", 20)

    def validate_category(self, value):
        return self._check_length(self._text(value), "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_length(self._text(value), "Publisher", 30, required=False)

    def validate_date(self, value):
        text = self._text(value)
        if text == "":
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not _DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        return True, ""

    def validate_yes_no(self, value):
        if self._text(value).lower() in ("y", "n", "yes", "no"):
            return True, ""
        return False, "Please enter y or n."


validator = Validator()
