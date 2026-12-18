"""Input validation helpers used by the CLI and the services."""
import re
from datetime import datetime


def _clean(value):
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Validates user input and returns (is_valid, error_message) tuples."""

    MIN_PASSWORD_LENGTH = 8
    MAX_PASSWORD_LENGTH = 32  # matches the Password VARCHAR(32) column width in the PRD schema
    MAX_STUDENT_ID_LENGTH = 20
    MAX_NAME_LENGTH = 20
    MAX_TEL_LENGTH = 30
    MAX_BOOK_ID_LENGTH = 30
    MAX_BOOK_NAME_LENGTH = 30
    MAX_AUTHOR_LENGTH = 20
    MAX_CATEGORY_LENGTH = 10
    MAX_PUBLISHER_LENGTH = 30

    _CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
    _DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")

    def contains_control_chars(self, value):
        return bool(self._CONTROL_CHARS.search("" if value is None else str(value)))

    def validate_student_id(self, value):
        text = _clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > self.MAX_STUDENT_ID_LENGTH:
            return False, f"Student ID must be at most {self.MAX_STUDENT_ID_LENGTH} characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password must be non-empty, 8-32 characters, contain a letter and a digit,
        and be free of control characters."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if self.contains_control_chars(text):
            return False, "Password contains illegal control characters."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak. Use at least {self.MIN_PASSWORD_LENGTH} characters."
        if not (re.search(r"[A-Za-z]", text) and re.search(r"\d", text)):
            return False, "Password is too weak. Use both letters and digits."
        return True, ""

    def validate_name(self, value):
        text = _clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > self.MAX_NAME_LENGTH:
            return False, f"Name must be 1-{self.MAX_NAME_LENGTH} characters."
        if not re.fullmatch(r"[\w .'\-]+", text):
            return False, "Name may only contain letters (English or Chinese), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; when given it must be a phone number or e-mail."""
        text = _clean(value)
        if not text:
            return True, ""
        if len(text) > self.MAX_TEL_LENGTH:
            return False, f"Contact must be at most {self.MAX_TEL_LENGTH} characters."
        if re.fullmatch(r"\+?[0-9\- ()]{3,}", text) or re.fullmatch(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        text = _clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > self.MAX_BOOK_ID_LENGTH:
            return False, f"Book ID must be at most {self.MAX_BOOK_ID_LENGTH} characters."
        if not re.fullmatch(r"[A-Za-z0-9\-]+", text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = _clean(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > self.MAX_BOOK_NAME_LENGTH:
            return False, f"Book title must be at most {self.MAX_BOOK_NAME_LENGTH} characters."
        if self.contains_control_chars(text):
            return False, "Book title contains illegal control characters."
        return True, ""

    def validate_author(self, value):
        text = _clean(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > self.MAX_AUTHOR_LENGTH:
            return False, f"Author must be at most {self.MAX_AUTHOR_LENGTH} characters."
        if self.contains_control_chars(text):
            return False, "Author contains illegal control characters."
        return True, ""

    def validate_category(self, value):
        """Category is optional."""
        text = _clean(value)
        if not text:
            return True, ""
        if len(text) > self.MAX_CATEGORY_LENGTH:
            return False, f"Category must be at most {self.MAX_CATEGORY_LENGTH} characters."
        return True, ""

    def validate_publisher(self, value):
        """Publisher is optional."""
        text = _clean(value)
        if not text:
            return True, ""
        if len(text) > self.MAX_PUBLISHER_LENGTH:
            return False, f"Publisher must be at most {self.MAX_PUBLISHER_LENGTH} characters."
        return True, ""

    def validate_date(self, value):
        """Dates must use the YYYY-MM-DD format and be real calendar dates."""
        text = _clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self._DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-05-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. The date does not exist."
        return True, ""

    def validate_non_negative_int(self, value):
        text = _clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not re.fullmatch(r"\d{1,7}", text):
            return False, "Quantity must be a non-negative whole number (at most 7 digits)."
        return True, ""


validator = Validator()
