"""Input validation rules for user, book and circulation data."""

import re
from datetime import date, datetime

from config.settings import (
    AUTHOR_MAX_LENGTH,
    BOOK_ID_MAX_LENGTH,
    BOOK_TITLE_MAX_LENGTH,
    CATEGORY_MAX_LENGTH,
    NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    PUBLISHER_MAX_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
    TEL_MAX_LENGTH,
)

# Control characters and symbols that are never accepted in free text fields.
_ILLEGAL_TEXT = re.compile(r"[\x00-\x1f\x7f<>{}\[\]\\|;\"`$*=]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z .'\-]+")
_TEL_RE = re.compile(r"[0-9A-Za-z+ \-()@._]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
_INT_RE = re.compile(r"\d+")


class Validator:
    """Validation helpers. Every method returns (bool valid, str error_message)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def _check_text(self, value, label, min_len, max_len, pattern=None, required=True):
        text = self._text(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        if _ILLEGAL_TEXT.search(text):
            return False, f"{label} contains illegal characters (e.g. < > ; \" ' ` $ * = or control characters)."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{label} contains unsupported characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 4-20 letters or digits, not empty."""
        return self._check_text(value, "Student ID", STUDENT_ID_MIN_LENGTH,
                                STUDENT_ID_MAX_LENGTH, _STUDENT_ID_RE)

    def validate_password(self, value):
        """Password: 6-20 characters, not empty."""
        raw = self._text(value)
        if not raw:
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password must not exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese or English letters."""
        return self._check_text(value, "Name", 1, NAME_MAX_LENGTH, _NAME_RE)

    def validate_tel(self, value):
        """Contact (optional): phone number or e-mail, up to 30 characters."""
        return self._check_text(value, "Contact", 1, TEL_MAX_LENGTH, _TEL_RE, required=False)

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits, '-', '_' or '.' (ISBN recommended)."""
        return self._check_text(value, "Book ID", 1, BOOK_ID_MAX_LENGTH, _BOOK_ID_RE)

    def validate_book_title(self, value):
        """Book title: 1-30 characters."""
        return self._check_text(value, "Book title", 1, BOOK_TITLE_MAX_LENGTH)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_text(value, "Author", 1, AUTHOR_MAX_LENGTH)

    def validate_category(self, value):
        """Category (optional): up to 10 characters."""
        return self._check_text(value, "Category", 1, CATEGORY_MAX_LENGTH, required=False)

    def validate_publisher(self, value):
        """Publisher (optional): up to 30 characters."""
        return self._check_text(value, "Publisher", 1, PUBLISHER_MAX_LENGTH, required=False)

    def validate_date(self, value):
        """Date in standard YYYY-MM-DD format that is a real calendar date.

        Date and datetime objects are accepted directly.
        """
        if isinstance(value, datetime):
            return True, ""
        if isinstance(value, date):
            return True, ""
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Use the format YYYY-MM-DD and a real calendar date (e.g. 2021-09-01)."
        return True, ""

    def validate_publish_time(self, value):
        """Publication date (optional): empty is allowed, otherwise must be a valid date."""
        if not self._text(value).strip():
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        """Non-negative whole number."""
        text = self._text(value).strip()
        if not text:
            return False, "Quantity cannot be empty."
        if not _INT_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
