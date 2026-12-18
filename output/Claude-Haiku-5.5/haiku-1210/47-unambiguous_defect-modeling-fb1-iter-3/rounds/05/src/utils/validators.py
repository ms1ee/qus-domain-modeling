"""Input validation rules for user, book and circulation data."""
import re
from datetime import datetime

MAX_STOCK = 100000


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


class Validator:
    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
    _PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    _DIGITS_RE = re.compile(r"[0-9]+")
    _CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    def validate_student_id(self, value):
        s = clean_text(value)
        if not s:
            return False, "Student ID cannot be empty."
        if len(s) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if len(s) > 10:
            return False, "Student ID is too long (maximum 10 characters)."
        if not self._STUDENT_ID_RE.fullmatch(s):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        s = clean_text(value)
        if not s:
            return False, "Name cannot be empty."
        if len(s) > 20:
            return False, "Name is too long (maximum 20 characters)."
        if not self._NAME_RE.fullmatch(s):
            return False, "Name may only contain letters, Chinese characters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        s = "" if value is None else str(value)
        if not s:
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in s):
            return False, "Password must not contain spaces."
        if len(s) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(s) > 32:
            return False, "Password is too long (maximum 32 characters)."
        return True, ""

    def validate_tel(self, value):
        """Contact details are optional; when given they must be a phone number or e-mail."""
        s = clean_text(value)
        if not s:
            return True, ""
        if len(s) > 30:
            return False, "Contact is too long (maximum 30 characters)."
        if self._PHONE_RE.fullmatch(s) or self._EMAIL_RE.fullmatch(s):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        s = clean_text(value)
        if not s:
            return False, "Book ID cannot be empty."
        if len(s) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not self._BOOK_ID_RE.fullmatch(s):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_text(self, value, label, max_len, required=True):
        s = clean_text(value)
        if not s:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if self._CONTROL_RE.search(s):
            return False, f"{label} contains illegal control characters."
        if len(s) > max_len:
            return False, f"{label} is too long (maximum {max_len} characters)."
        return True, ""

    def validate_date(self, value):
        s = clean_text(value)
        if not self._DATE_RE.fullmatch(s):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        s = clean_text(value)
        if not self._DIGITS_RE.fullmatch(s):
            return False, "Stock quantity must be a non-negative integer."
        if int(s) > MAX_STOCK:
            return False, f"Stock quantity is too large (maximum {MAX_STOCK})."
        return True, ""


validator = Validator()
