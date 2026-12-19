"""Input validation rules shared by the services and the console UI."""

import re
from datetime import datetime

_ALNUM_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\w .\-'·]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9_.\-]+")
_TEL_RE = re.compile(r"[0-9+()\- ]+|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)
_INT_RE = re.compile(r"\d+", re.ASCII)


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_illegal_chars(text: str) -> bool:
        return any(ord(ch) < 32 or ord(ch) == 127 or ch in "<>" for ch in text)

    def _check_text(self, value, label, min_len, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self._has_illegal_chars(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        ok, error = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, error
        if not _ALNUM_RE.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not _NAME_RE.fullmatch(self._text(value)):
            return False, "Name may only contain letters, digits, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        ok, error = self._check_text(value, "Contact", 1, 30, required=False)
        if not ok or self._text(value) == "":
            return ok, error
        if not _TEL_RE.fullmatch(self._text(value)):
            return False, "Contact must be a phone number or an e-mail address."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not _BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        """Strict YYYY-MM-DD validation including calendar validity."""
        text = self._text(value)
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _INT_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 1_000_000:
            return False, "Stock quantity is too large (maximum 1000000)."
        return True, ""


validator = Validator()
