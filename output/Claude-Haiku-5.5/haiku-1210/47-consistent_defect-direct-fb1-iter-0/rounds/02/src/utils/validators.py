"""Input validation helpers used by the menus and the services."""

import re
from datetime import datetime


def clean_text(value):
    """Return the value as a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    """Validation rules for user, book, circulation and file input.

    Each validate_* method returns (bool valid, str error_message).
    """

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
    EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 30:
            return False, "Student ID must be 1-30 characters long."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.fullmatch(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, '.', ' and -."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if self.PHONE_PATTERN.fullmatch(text) or self.EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters long."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style)."
        return True, ""

    def validate_book_title(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if _has_control_chars(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if _has_control_chars(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if _has_control_chars(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if _has_control_chars(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date is required (format YYYY-MM-DD)."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not text:
            return False, "A number is required."
        try:
            number = int(text)
        except ValueError:
            return False, "Please enter a whole number."
        if number < 0:
            return False, "The number must not be negative."
        return True, ""

    def validate_file_path(self, value):
        text = clean_text(value)
        if not text:
            return False, "A file path is required."
        if "\x00" in text or len(text) > 255:
            return False, "The file path is invalid."
        return True, ""


validator = Validator()
