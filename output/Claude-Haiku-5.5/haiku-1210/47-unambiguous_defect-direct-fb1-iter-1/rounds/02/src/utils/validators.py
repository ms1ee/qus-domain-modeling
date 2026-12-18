"""Input validation. Every validator returns (bool valid, str error)."""
import re
from datetime import datetime


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]{4,15}$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-()]{4,28}$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]{0,29}$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    INT_RE = re.compile(r"^\d{1,7}$")

    def _check_text(self, value, label, min_len, max_len):
        if len(value) < min_len:
            return False, f"{label} cannot be empty."
        if len(value) > max_len:
            return False, f"{label} is too long (maximum {max_len} characters)."
        if _has_control_chars(value):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        value = clean_text(value)
        if not value:
            return False, "Student ID cannot be empty."
        if len(value) > 15:
            return False, "Student ID is too long (maximum 15 characters)."
        if len(value) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if not self.STUDENT_ID_RE.match(value):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        value = "" if value is None else str(value)
        if value == "":
            return False, "Password cannot be empty."
        if len(value) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(value) > 20:
            return False, "Password is too long (maximum 20 characters)."
        if any(ch.isspace() for ch in value):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        value = clean_text(value)
        if not value:
            return False, "Name cannot be empty."
        if len(value) > 20:
            return False, "Name is too long (maximum 20 characters)."
        if not self.NAME_RE.match(value):
            return False, "Name may contain only Chinese characters, letters, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address."""
        value = clean_text(value)
        if not value:
            return True, ""
        if len(value) > 30:
            return False, "Contact is too long (maximum 30 characters)."
        if self.PHONE_RE.match(value) or self.EMAIL_RE.match(value):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        value = clean_text(value)
        if not value:
            return False, "Book ID cannot be empty."
        if len(value) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not self.BOOK_ID_RE.match(value):
            return False, "Book ID may contain letters, digits, '-', '_' and '.' only (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        value = clean_text(value)
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        value = clean_text(value)
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        """Optional category, 1-10 characters."""
        value = clean_text(value)
        if not value:
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Optional publisher, 1-30 characters."""
        value = clean_text(value)
        if not value:
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Strict YYYY-MM-DD date that exists in the calendar."""
        value = clean_text(value)
        if not value:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(value):
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-01-31)."
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        value = clean_text(value)
        if not value:
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        value = clean_text(value)
        if not self.INT_RE.match(value):
            return False, "Please enter a non-negative whole number (up to 7 digits)."
        return True, ""


validator = Validator()
