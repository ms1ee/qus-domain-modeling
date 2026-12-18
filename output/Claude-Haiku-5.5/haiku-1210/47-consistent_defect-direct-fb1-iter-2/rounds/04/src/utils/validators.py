"""Input validation rules for user-entered data."""
import re
from datetime import datetime

_ALNUM_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_TEL_RE = re.compile(r"\+?[0-9A-Za-z .()\-@_]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_./]+")
_STOCK_RE = re.compile(r"[0-9]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

MAX_STOCK = 100000
MAX_STUDENT_ID_LENGTH = 30


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def first_error(*results):
    """Given (bool, message) tuples, return the first error message or None."""
    for ok, message in results:
        if not ok:
            return message
    return None


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > MAX_STUDENT_ID_LENGTH:
            return False, f"Student ID cannot exceed {MAX_STUDENT_ID_LENGTH} characters."
        if not _ALNUM_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may contain only letters (English or Chinese), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; an empty value is valid."""
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not _TEL_RE.fullmatch(text):
            return False, "Contact may contain only digits, letters, spaces and + ( ) - @ _ ."
        return True, ""

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits, and - _ . /"
        return True, ""

    def validate_book_title(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name cannot exceed 20 characters."
        return True, ""

    def validate_category(self, value):
        """Category is optional."""
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        """Publisher is optional."""
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_date(self, value):
        """Validate a YYYY-MM-DD calendar date."""
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_optional_date(self, value):
        """Publication date is optional; an empty value is valid."""
        if clean_text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = clean_text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity cannot exceed {MAX_STOCK}."
        return True, ""


validator = Validator()
