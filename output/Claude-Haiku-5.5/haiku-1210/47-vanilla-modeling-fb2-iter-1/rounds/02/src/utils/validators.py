"""Input validation rules for user, book, and circulation data.

Every validation method returns a tuple ``(is_valid, error_message)``.
Optional fields are valid when empty.
"""

import re
from datetime import date, datetime

_NAME_EXTRA_CHARS = frozenset(" .-'\u00b7")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
_TEL_RE = re.compile(r"[0-9A-Za-z+\-() ._@]+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DIGITS_RE = re.compile(r"[0-9]+")

_DATE_FORMAT_ERROR = "Invalid date format: use YYYY-MM-DD."
_DATE_EMPTY_ERROR = "Invalid date: the date cannot be empty (use YYYY-MM-DD)."
_DATE_NONEXISTENT_ERROR = "Invalid date: the calendar date does not exist."


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _is_printable(text: str) -> bool:
    return all(ch.isprintable() for ch in text)


class Validator:
    """Collection of field-level validation rules."""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not all(ch.isalpha() or ch in _NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (English or Chinese), spaces, and . - ' characters."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not _TEL_RE.fullmatch(text):
            return False, "Contact information contains invalid characters."
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        text = _text(value)
        if not text:
            return False, "Title cannot be empty."
        if len(text) > 30:
            return False, "Title cannot exceed 30 characters."
        if not _is_printable(text):
            return False, "Title contains control characters."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if not _is_printable(text):
            return False, "Author contains control characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if not _is_printable(text):
            return False, "Category contains control characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if not _is_printable(text):
            return False, "Publisher contains control characters."
        return True, ""

    def validate_date(self, value):
        """Validate a date given as a YYYY-MM-DD string (or a date object).

        The string must be exactly in YYYY-MM-DD form with no surrounding
        whitespace, and the calendar date must exist.
        """
        if isinstance(value, (datetime, date)):
            return True, ""
        if not isinstance(value, str):
            return False, _DATE_FORMAT_ERROR
        if value == "":
            return False, _DATE_EMPTY_ERROR
        if not _DATE_RE.fullmatch(value):
            return False, _DATE_FORMAT_ERROR
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return False, _DATE_NONEXISTENT_ERROR
        return True, ""

    def validate_optional_date(self, value):
        if _text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        if isinstance(value, int):
            if value < 0:
                return False, "Stock quantity must be a non-negative integer."
            return True, ""
        if isinstance(value, float) and value.is_integer() and value >= 0:
            return True, ""
        text = _text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _DIGITS_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
