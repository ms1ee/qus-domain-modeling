"""Input validation rules for the library management system."""
import re
from datetime import datetime

_CONTROL_OR_SYMBOL_RE = re.compile(r"[\x00-\x1f\x7f<>;\\`]")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ()]{4,29}$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INT_RE = re.compile(r"^[0-9]+$")

MAX_PASSWORD_LENGTH = 64
MAX_STOCK = 100000


def _text(value):
    return "" if value is None else str(value).strip()


class Validator:
    """Validates user and book input. Every method returns (bool valid, str error)."""

    def _check_text(self, value, label, min_len, max_len):
        text = _text(value)
        if len(text) < min_len:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters (got {len(text)})."
        if _CONTROL_OR_SYMBOL_RE.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        ok, err = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, err
        if not _STUDENT_ID_RE.match(_text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, err
        if not _NAME_RE.match(_text(value)):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots and hyphens."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        if _CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_tel(self, value):
        ok, err = self._check_text(value, "Contact", 1, 30)
        if not ok:
            return ok, err
        text = _text(value)
        if _PHONE_RE.match(text) or _EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = _text(value)
        if not _DATE_RE.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not _BOOK_ID_RE.match(_text(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30)

    def validate_stock(self, value):
        text = _text(value)
        if not _INT_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity is too large (maximum {MAX_STOCK})."
        return True, ""

    def validate_search_text(self, value):
        return self._check_text(value, "Search text", 1, 30)

    def validate_file_path(self, value):
        return self._check_text(value, "File path", 1, 260)


validator = Validator()
