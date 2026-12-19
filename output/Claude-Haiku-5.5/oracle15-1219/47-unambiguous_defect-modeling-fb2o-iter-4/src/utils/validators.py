"""Input validation rules for user, book, date and quantity data."""
import datetime
import re

from config.settings import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_ILLEGAL_CHARS = re.compile(r"[<>{}\\;`|]")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_ALNUM = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
_PHONE = re.compile(r"\+?[0-9][0-9\- ()]{2,28}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_FORMAT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_DIGITS = re.compile(r"[0-9]+")
MAX_STOCK = 100000


class Validator:
    """Validation helpers. Each returns (bool valid, str error_message)."""

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if _CONTROL_CHARS.search(text) or _ILLEGAL_CHARS.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID is too long (maximum {STUDENT_ID_MAX_LENGTH} characters)."
        if len(text) < STUDENT_ID_MIN_LENGTH:
            return False, f"Student ID is too short (minimum {STUDENT_ID_MIN_LENGTH} characters)."
        if not _ALNUM.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address."""
        valid, error = self._check_text(value, "Contact", 1, 30, required=False)
        if not valid:
            return False, error
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        valid, error = self._check_text(value, "Book ID", 1, 30)
        if not valid:
            return False, error
        if not _BOOK_ID.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_keyword(self, value):
        """Optional search keyword (used for fuzzy title search)."""
        return self._check_text(value, "Search keyword", 1, 30, required=False)

    def validate_date(self, value):
        """Standard date format YYYY-MM-DD, checking that the date actually exists."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_FORMAT.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2021-09-01)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        """Non-negative integer quantity."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _DIGITS.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity must not exceed {MAX_STOCK}."
        return True, ""


validator = Validator()
