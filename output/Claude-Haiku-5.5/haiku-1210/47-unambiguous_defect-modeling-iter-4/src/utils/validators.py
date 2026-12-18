"""Input validation rules for users, books, dates and numbers."""
import datetime
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*")
_TEL_RE = re.compile(r"[0-9A-Za-z+\-() .@_]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STOCK_RE = re.compile(r"\d{1,6}")
_UNSAFE_RE = re.compile(r"[\x00-\x1f\x7f<>\"';\\]")


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _safe_text(text: str) -> bool:
    return _UNSAFE_RE.search(text) is None


class Validator:
    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (4-20 letters or digits)."
        if len(text) > 20:
            return False, "Student ID is too long (max 20 characters)."
        if not _ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (min {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (max {PASSWORD_MAX_LENGTH} characters)."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name is too long (max 20 characters)."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may contain only Chinese characters, letters, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information is too long (max 30 characters)."
        if not _TEL_RE.fullmatch(text):
            return False, "Contact may contain only digits, letters, spaces and + - ( ) . @ _ ."
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (max 30 characters)."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title is too long (max 30 characters)."
        if not _safe_text(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name is too long (max 20 characters)."
        if not _safe_text(text):
            return False, "Author name contains illegal characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category is too long (max 10 characters)."
        if not _safe_text(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher is too long (max 30 characters)."
        if not _safe_text(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative whole number."
        text = _text(value)
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number (max 6 digits)."
        return True, ""

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Check the month and day."
        return True, ""


validator = Validator()
