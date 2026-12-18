"""Input validation rules for user-entered data."""

import re
from datetime import datetime

FORBIDDEN_CHARACTERS = set('<>{}[]\\;"`|')
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
TEL_PATTERN = re.compile(r"[A-Za-z0-9+\-_ ().@]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32  # PRD 3.2.1 and the user table schema (VARCHAR(32))


def clean_text(value) -> str:
    """Convert a value to a stripped string ("" for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Collection of validation methods. Each returns (is_valid, error_message)."""

    def validate_student_id(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value) -> tuple[bool, str]:
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not NAME_PATTERN.fullmatch(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not TEL_PATTERN.fullmatch(text):
            return False, "Contact may only contain digits, letters, spaces and + - _ ( ) . @ characters."
        return True, ""

    def _validate_free_text(self, value, field: str, max_len: int, required: bool) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if CONTROL_CHARACTERS.search(text) or any(ch in FORBIDDEN_CHARACTERS for ch in text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_book_name(self, value) -> tuple[bool, str]:
        return self._validate_free_text(value, "Book title", 30, True)

    def validate_author(self, value) -> tuple[bool, str]:
        return self._validate_free_text(value, "Author", 20, True)

    def validate_category(self, value) -> tuple[bool, str]:
        return self._validate_free_text(value, "Category", 10, False)

    def validate_publisher(self, value) -> tuple[bool, str]:
        return self._validate_free_text(value, "Publisher", 30, False)

    def validate_keyword(self, value) -> tuple[bool, str]:
        return self._validate_free_text(value, "Keyword", 30, True)

    def validate_book_id(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_date(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty."
        if not DATE_PATTERN.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value) -> tuple[bool, str]:
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value) -> tuple[bool, str]:
        text = clean_text(value)
        if not text:
            return False, "Quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Quantity must be a whole number."
        if number < 0:
            return False, "Quantity cannot be negative."
        if number > 1_000_000:
            return False, "Quantity is too large."
        return True, ""


validator = Validator()
