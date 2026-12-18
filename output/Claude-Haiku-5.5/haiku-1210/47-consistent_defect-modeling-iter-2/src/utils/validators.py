"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]{0,19}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{0,28}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STOCK_RE = re.compile(r"\d{1,6}")


def _text(value):
    return "" if value is None else str(value)


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    """Validation rules for user, book, circulation and file inputs."""

    def validate_student_id(self, value):
        text = _text(value)
        if text == "":
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must not exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = _text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password must not exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if text == "":
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must not exceed 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, '.', apostrophes or '-'."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if text == "":
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        text = _text(value)
        if text == "":
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = _text(value)
        if text.strip() == "":
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must not exceed 30 characters."
        if _has_control_chars(text):
            return False, "Book title contains illegal control characters."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if text.strip() == "":
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must not exceed 20 characters."
        if _has_control_chars(text):
            return False, "Author contains illegal control characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if text == "":
            return True, ""  # optional field
        if len(text) > 10:
            return False, "Category must not exceed 10 characters."
        if _has_control_chars(text):
            return False, "Category contains illegal control characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if text == "":
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Publisher must not exceed 30 characters."
        if _has_control_chars(text):
            return False, "Publisher contains illegal control characters."
        return True, ""

    def validate_date(self, value):
        text = _text(value)
        if text == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this is not a real calendar date."
        return True, ""

    def validate_stock(self, value):
        text = _text(value).strip()
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        return True, ""

    def validate_file_path(self, value):
        text = _text(value)
        if text == "":
            return False, "File path cannot be empty."
        if len(text) > 500:
            return False, "File path is too long."
        if _has_control_chars(text):
            return False, "File path contains illegal characters."
        return True, ""


validator = Validator()
