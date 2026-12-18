"""Input validation rules for all user-supplied data."""
import re
from datetime import datetime

from config.settings import (MAX_STOCK, PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH,
                             STUDENT_ID_MAX_LENGTH, STUDENT_ID_MIN_LENGTH)

ILLEGAL_CHARS = frozenset('<>{}[]|\\;`"')
_NAME_EXTRA_CHARS = frozenset(" .-'\u00b7")
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
_PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ()]{4,28}[0-9]")
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_INT_PATTERN = re.compile(r"[0-9]+")


class Validator:
    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def has_illegal_characters(value) -> bool:
        for ch in str(value):
            if ch in ILLEGAL_CHARS or ord(ch) < 32 or ord(ch) == 127:
                return True
        return False

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < STUDENT_ID_MIN_LENGTH or len(text) > STUDENT_ID_MAX_LENGTH:
            return False, (f"Student ID must be {STUDENT_ID_MIN_LENGTH}-{STUDENT_ID_MAX_LENGTH} "
                           "characters long.")
        if not text.isascii() or not text.isalnum():
            return False, "Student ID may only contain English letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if any(ch.isspace() or ord(ch) < 32 for ch in text):
            return False, "Password cannot contain spaces or control characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        return True, ""

    def validate_name(self, value):
        text = self._clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters long."
        if not all(ch.isalpha() or ch in _NAME_EXTRA_CHARS for ch in text):
            return False, ("Name may only contain letters (English or Chinese), spaces, "
                           "dots, hyphens and apostrophes.")
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; an empty value is valid."""
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters long."
        if _PHONE_PATTERN.fullmatch(text) or _EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date string, including calendar validity."""
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist in the calendar."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not _BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_text(self, value, label, max_length, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_length:
            return False, f"{label} must be at most {max_length} characters long."
        if self.has_illegal_characters(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_non_negative_int(self, value, label="Quantity", maximum=MAX_STOCK):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if not _INT_PATTERN.fullmatch(text):
            return False, f"{label} must be a non-negative whole number."
        if int(text) > maximum:
            return False, f"{label} must not exceed {maximum}."
        return True, ""


validator = Validator()
