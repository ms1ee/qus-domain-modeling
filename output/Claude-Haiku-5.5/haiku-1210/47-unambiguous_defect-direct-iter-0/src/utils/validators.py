"""Input validation rules for students, books, dates and quantities."""
import re
from datetime import datetime

from config.settings import PASSWORD_MIN_LENGTH, PASSWORD_MAX_LENGTH, DATE_FORMAT

_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{4,10}")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]*")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
_QUANTITY_RE = re.compile(r"\d{1,6}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def _clean(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


class Validator:
    """Validates user and book input. Every method returns (bool valid, str error)."""

    @staticmethod
    def _check_text(value, label, min_len, max_len, required=True):
        text = _clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if _CONTROL_RE.search(text):
            return False, f"{label} contains invalid control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} is too long (maximum {max_len} characters)."
        return True, ""

    def validate_student_id(self, value):
        text = _clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (use 4-10 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (use 4-10 characters)."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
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
        ok, message = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, message
        if not _NAME_RE.fullmatch(_clean(value)):
            return False, ("Name must start with a letter or Chinese character and may only "
                           "contain letters, Chinese characters, spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_contact(self, value):
        """Optional contact: a phone number or an email address (max 30 characters)."""
        text = _clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact is too long (maximum 30 characters)."
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = _clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID must be 1-30 characters: letters, digits or hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        text = _clean(value)
        if not text:
            return False, f"Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not _clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = _clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not _QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""


validator = Validator()
