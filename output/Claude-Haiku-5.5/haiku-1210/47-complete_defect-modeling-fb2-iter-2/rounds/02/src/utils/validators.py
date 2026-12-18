"""Input validation rules for user-supplied data."""
import re
from datetime import date, datetime

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\w .\-·]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_TEL_RE = re.compile(r"[0-9+\-() ]+")
_EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_ILLEGAL_RE = re.compile(r"[\x00-\x1f\x7f<>]")
_LETTER_RE = re.compile(r"[A-Za-z]")
_DIGIT_RE = re.compile(r"[0-9]")
_MIN_PASSWORD_LENGTH = 6
_MAX_PASSWORD_LENGTH = 64
_MIN_YEAR = 1900
_MAX_YEAR = 2100


class Validator:
    """Each validate_* method returns (bool valid, str error_message)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _length(text, field, max_len):
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters (got {len(text)})."
        return True, ""

    @staticmethod
    def _has_illegal(text):
        return bool(_ILLEGAL_RE.search(text))

    def validate_student_id(self, value):
        text = self._text(value)
        ok, msg = self._length(text, "Student ID", 20)
        if not ok:
            return ok, msg
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        """Password: not empty, 6-64 characters, containing at least one letter and one digit."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < _MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {_MIN_PASSWORD_LENGTH} characters."
        if len(text) > _MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {_MAX_PASSWORD_LENGTH} characters."
        if not _LETTER_RE.search(text) or not _DIGIT_RE.search(text):
            return False, "Password is too weak: it must contain at least one letter and one digit."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, msg = self._length(text, "Name", 20)
        if not ok:
            return ok, msg
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain letters, digits, spaces, dots, hyphens and middle dots."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail, up to 30 characters."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _EMAIL_RE.fullmatch(text) or _TEL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_date(self, value):
        """Date in strict YYYY-MM-DD format (date objects are accepted and converted)."""
        if isinstance(value, datetime):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        if isinstance(value, date):
            value = value.isoformat()
        if value is None:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not isinstance(value, str):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        if not value.strip():
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if value != value.strip() or not _DATE_RE.fullmatch(value):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            parsed = datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Check the day and month."
        if not _MIN_YEAR <= parsed.year <= _MAX_YEAR:
            return False, f"Year must be between {_MIN_YEAR} and {_MAX_YEAR}."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        ok, msg = self._length(text, "Book ID", 30)
        if not ok:
            return ok, msg
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        ok, msg = self._length(text, "Book title", 30)
        if not ok:
            return ok, msg
        if self._has_illegal(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        ok, msg = self._length(text, "Author", 20)
        if not ok:
            return ok, msg
        if self._has_illegal(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        """Optional category, up to 10 characters."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        if self._has_illegal(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        """Optional publisher, up to 30 characters."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters."
        if self._has_illegal(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def validate_stock(self, value):
        """Stock quantity: non-negative integer."""
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity must not be negative."
        if number > 1000000:
            return False, "Stock quantity is unreasonably large (max 1000000)."
        return True, ""


validator = Validator()
