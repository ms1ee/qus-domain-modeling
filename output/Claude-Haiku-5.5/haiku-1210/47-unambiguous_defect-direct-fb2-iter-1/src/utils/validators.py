"""Input validation rules for users, books and circulation data."""

import datetime
import re

from config.settings import (
    MAX_STOCK_QUANTITY,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_PHONE_RE = re.compile(r"\+?[0-9][0-9 \-]{4,28}[0-9]")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_RE = re.compile(r"-?\d+")


class Validator:
    """Validation helpers. Every validate_* method returns (bool valid, str error)."""

    @staticmethod
    def clean(value):
        """Remove control characters and surrounding whitespace."""
        if value is None:
            return ""
        return _CONTROL_CHARS.sub("", str(value)).strip()

    @staticmethod
    def to_int(value):
        """Convert a clean integer string to int, or None if it is not an integer."""
        text = Validator.clean(value)
        if not _INT_RE.fullmatch(text):
            return None
        return int(text)

    def _check_text(self, value, label, min_len, max_len, required=True):
        text = self.clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Student ID cannot be empty."
        if any(ch.isspace() for ch in raw):
            return False, "Student ID cannot contain spaces."
        if len(raw) < STUDENT_ID_MIN_LENGTH:
            return False, f"Student ID must be at least {STUDENT_ID_MIN_LENGTH} characters."
        if len(raw) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID must be at most {STUDENT_ID_MAX_LENGTH} characters."
        if not _STUDENT_ID_RE.fullmatch(raw):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        if any(ch.isspace() for ch in raw):
            return False, "Password cannot contain spaces."
        if _CONTROL_CHARS.search(raw):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value, required=True):
        ok, msg = self._check_text(value, "Name", 1, 20, required)
        if not ok:
            return False, msg
        text = self.clean(value)
        if text and not _NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return False, msg
        if not _BOOK_ID_RE.fullmatch(self.clean(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value, required=False):
        return self._check_text(value, "Category", 1, 10, required)

    def validate_publisher(self, value, required=False):
        return self._check_text(value, "Publisher", 1, 30, required)

    def validate_tel(self, value, required=False):
        ok, msg = self._check_text(value, "Contact", 1, 30, required)
        if not ok:
            return False, msg
        text = self.clean(value)
        if not text:
            return True, ""
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number (digits, optional leading +, spaces or hyphens) or an email address."

    def validate_date(self, value, required=True):
        text = self.clean(value)
        if not text:
            if required:
                return False, "Date cannot be empty. Use YYYY-MM-DD."
            return True, ""
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-05-31)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = self.clean(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        number = self.to_int(text)
        if number is None:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > MAX_STOCK_QUANTITY:
            return False, f"Stock quantity is too large (maximum {MAX_STOCK_QUANTITY})."
        return True, ""

    def validate_admin_flag(self, value):
        if self.clean(value) not in ("0", "1"):
            return False, "Role must be 1 (administrator) or 0 (regular user)."
        return True, ""


validator = Validator()
