"""Input validation rules for user, book and circulation data.

Every validator returns a tuple (is_valid: bool, error_message: str).
An empty error message means the value is valid.
"""

import datetime
import re

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"\S+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _text(value):
    """Normalise a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


def _printable(text):
    return all(ch.isprintable() for ch in text)


class Validator:
    """Collection of field-level validation rules."""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if not _printable(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not all(ch.isalpha() or ch in " .-'" for ch in text):
            return False, ("Name may contain only letters (Chinese or English), "
                           "spaces, dots, hyphens and apostrophes.")
        return True, ""

    def validate_contact(self, value):
        """Contact information is optional; when given it must be 1-30 characters."""
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if not all(ch.isalnum() or ch in "+-()@._ " for ch in text):
            return False, "Contact may contain only phone or email characters."
        return True, ""

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use the format YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Enter a valid YYYY-MM-DD date."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: non-empty, 1-30 characters, no whitespace or control characters."""
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.fullmatch(text) or not _printable(text):
            return False, "Book ID cannot contain spaces or control characters."
        return True, ""

    def validate_book_title(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be at most 30 characters."
        if not _printable(text):
            return False, "Book title contains invalid characters."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name must be at most 20 characters."
        if not _printable(text):
            return False, "Author name contains invalid characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        if not _printable(text):
            return False, "Category contains invalid characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        if not _printable(text):
            return False, "Publisher contains invalid characters."
        return True, ""

    def validate_publish_time(self, value):
        text = _text(value)
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value):
        text = _text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a non-negative whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 1000000:
            return False, "Stock quantity is too large."
        return True, ""


validator = Validator()
