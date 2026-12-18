"""Input validation rules used by the command-line interface and the services."""
import re
from datetime import datetime

_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_CONTACT_RE = re.compile(r"[0-9A-Za-z+\-()@. ]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ILLEGAL_CHARS = set("<>;\"'\\`{}|")

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 20


class Validator:
    """Collection of field validators. Every method returns (bool valid, str error)."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_length(text, min_len, max_len, field):
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        return True, ""

    @staticmethod
    def _check_illegal(text, field):
        bad = sorted({ch for ch in text if ch in _ILLEGAL_CHARS or ord(ch) < 32})
        if bad:
            shown = " ".join(repr(ch) for ch in bad)
            return False, f"{field} contains illegal characters: {shown}"
        return True, ""

    def _text_field(self, value, field, min_len, max_len, required=True):
        text = self._clean(value)
        if not text and not required:
            return True, ""
        ok, err = self._check_length(text, min_len, max_len, field)
        if not ok:
            return ok, err
        return self._check_illegal(text, field)

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (maximum 10 characters)."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too short (minimum {PASSWORD_MIN_LENGTH} characters)."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password is too long (maximum {PASSWORD_MAX_LENGTH} characters)."
        if any(ord(ch) < 32 for ch in raw):
            return False, "Password contains control characters."
        return True, ""

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-05-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._clean(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_name(self, value):
        text = self._clean(value)
        ok, err = self._check_length(text, 1, 20, "Name")
        if not ok:
            return ok, err
        if not _NAME_RE.fullmatch(text):
            return False, ("Name may only contain English letters, Chinese characters, "
                           "spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        ok, err = self._check_length(text, 1, 30, "Book ID")
        if not ok:
            return ok, err
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._text_field(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text_field(value, "Author", 1, 20)

    def validate_category(self, value, required=False):
        return self._text_field(value, "Category", 1, 10, required)

    def validate_publisher(self, value, required=False):
        return self._text_field(value, "Publisher", 1, 30, required)

    def validate_contact(self, value, required=False):
        text = self._clean(value)
        if not text and not required:
            return True, ""
        ok, err = self._check_length(text, 1, 30, "Contact")
        if not ok:
            return ok, err
        if not _CONTACT_RE.fullmatch(text):
            return False, "Contact may only contain digits, letters, + - ( ) @ . and spaces."
        return True, ""

    def validate_stock(self, value):
        text = self._clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not text.isdigit():
            return False, "Stock quantity must be a non-negative integer."
        return True, ""

    def validate_search_keyword(self, value):
        return self._text_field(value, "Search keyword", 1, 50)


validator = Validator()
