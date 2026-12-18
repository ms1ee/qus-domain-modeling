"""Input validation rules for users, books, dates and search terms."""

import re
from datetime import datetime

from config.settings import (
    AUTHOR_MAX_LENGTH,
    BOOK_ID_MAX_LENGTH,
    BOOK_NAME_MAX_LENGTH,
    CATEGORY_MAX_LENGTH,
    CONTACT_MAX_LENGTH,
    MAX_STOCK,
    NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    PUBLISHER_MAX_LENGTH,
    SEARCH_TERM_MAX_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
_NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
_PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
_STOCK_PATTERN = re.compile(r"\d+")
_FORBIDDEN_CHARS = frozenset("<>{}[]\\|`;=$%*^~\"")


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, field, max_length, required=True):
        text = self._text(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) > max_length:
            return False, f"{field} must not exceed {max_length} characters."
        for ch in text:
            if ord(ch) < 32 or ord(ch) == 127 or ch in _FORBIDDEN_CHARS:
                return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < STUDENT_ID_MIN_LENGTH or len(text) > STUDENT_ID_MAX_LENGTH:
            return False, (f"Student ID must be {STUDENT_ID_MIN_LENGTH}-{STUDENT_ID_MAX_LENGTH} "
                           "characters long.")
        if not _STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", NAME_MAX_LENGTH)
        if not ok:
            return ok, msg
        if not _NAME_PATTERN.fullmatch(self._text(value)):
            return False, ("Name may contain only Chinese characters, English letters, spaces, "
                           "dots, apostrophes and hyphens.")
        return True, ""

    def validate_contact(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > CONTACT_MAX_LENGTH:
            return False, f"Contact must not exceed {CONTACT_MAX_LENGTH} characters."
        if _PHONE_PATTERN.fullmatch(text) or _EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number (e.g. +86 13800000000) or email address."

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", BOOK_ID_MAX_LENGTH)
        if not ok:
            return ok, msg
        if not _BOOK_ID_PATTERN.fullmatch(self._text(value)):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", BOOK_NAME_MAX_LENGTH)

    def validate_author(self, value):
        return self._check_text(value, "Author", AUTHOR_MAX_LENGTH)

    def validate_category(self, value):
        return self._check_text(value, "Category", CATEGORY_MAX_LENGTH, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", PUBLISHER_MAX_LENGTH, required=False)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: that day does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity must not exceed {MAX_STOCK}."
        return True, ""

    def validate_search_term(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > SEARCH_TERM_MAX_LENGTH:
            return False, f"Search term must not exceed {SEARCH_TERM_MAX_LENGTH} characters."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, "Search term contains illegal characters."
        return True, ""


validator = Validator()
