"""Input validation rules for the library management system."""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-()]{3,28}[0-9]$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STOCK_RE = re.compile(r"^\d+$")


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def first_error(*results):
    """Return the message of the first failed (valid, message) result, or '' if all passed."""
    for ok, message in results:
        if not ok:
            return message
    return ""


class Validator:
    """Validates user and book input against the PRD rules."""

    def _check_length(self, text, field, min_len, max_len):
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if _CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID is too long (maximum 20 characters)."
        if len(text) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        ok, message = self._check_length(text, "Name", 1, 20)
        if not ok:
            return ok, message
        if not _NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        if _CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if _PHONE_RE.match(text) or _EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        ok, message = self._check_length(text, "Book ID", 1, 30)
        if not ok:
            return ok, message
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book title cannot be empty."
        return self._check_length(text, "Book title", 1, 30)

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._check_length(text, "Author", 1, 20)

    def validate_category(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Publisher", 1, 30)

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Use the format YYYY-MM-DD with a real calendar date."
        if not 1000 <= parsed.year <= 2100:
            return False, "Date year must be between 1000 and 2100."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = clean_text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Stock quantity is too large (maximum 100000)."
        return True, ""


validator = Validator()
