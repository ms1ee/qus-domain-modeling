"""Input validation. Every validator returns (is_valid, error_message)."""
import datetime
import re

_FORBIDDEN_CHARS = set("<>;'\"\\`")
_MAX_STOCK = 1000000


class Validator:
    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    _TEL_RE = re.compile(r"[A-Za-z0-9@.+\-() ]+")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _NAME_EXTRA = set(" .'-")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_illegal_chars(text):
        return any(ch in _FORBIDDEN_CHARS or ord(ch) < 32 for ch in text)

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID must be at least 4 characters long."
        if len(text) > 10:
            return False, "Student ID must be at most 10 characters long."
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 20:
            return False, "Password must be at most 20 characters long."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters long."
        if not all(ch.isalpha() or ch in self._NAME_EXTRA for ch in text):
            return False, "Name may contain only letters (Chinese or English), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters long."
        if not self._TEL_RE.fullmatch(text):
            return False, "Contact may contain only letters, digits, spaces and + - ( ) @ ."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not self._BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN-style recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Title cannot be empty."
        if len(text) > 30:
            return False, "Title must be at most 30 characters long."
        if self._has_illegal_chars(text):
            return False, "Title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be at most 20 characters long."
        if self._has_illegal_chars(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters long."
        if self._has_illegal_chars(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters long."
        if self._has_illegal_chars(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty (use the format YYYY-MM-DD)."
        if not self._DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not text:
            return False, "Value cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Value must be a whole number."
        if number < 0:
            return False, "Value cannot be negative."
        if number > _MAX_STOCK:
            return False, f"Value must not exceed {_MAX_STOCK}."
        return True, ""


validator = Validator()
