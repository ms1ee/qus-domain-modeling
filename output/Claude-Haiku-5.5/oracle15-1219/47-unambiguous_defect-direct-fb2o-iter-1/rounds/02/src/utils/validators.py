"""Input validation rules for user, book, circulation and date data."""
import re
from datetime import datetime

from config.settings import (
    MAX_STOCK_QUANTITY,
    PASSWORD_MAX_LEN,
    PASSWORD_MIN_LEN,
    STUDENT_ID_MAX_LEN,
    STUDENT_ID_MIN_LEN,
)

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    _PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]*")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    @staticmethod
    def _length_check(text, field, min_len, max_len):
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        ok, msg = self._length_check(text, "Student ID", STUDENT_ID_MIN_LEN, STUDENT_ID_MAX_LEN)
        if not ok:
            return False, msg
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or symbols)."
        return True, ""

    def validate_password(self, value):
        text = self._text(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LEN:
            return False, f"Password must be at least {PASSWORD_MIN_LEN} characters."
        if len(text) > PASSWORD_MAX_LEN:
            return False, f"Password must not exceed {PASSWORD_MAX_LEN} characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        if not (any(ch.isalpha() for ch in text) and any(ch.isdigit() for ch in text)):
            return True, "Note: a mix of letters and digits is recommended."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        ok, msg = self._length_check(text, "Name", 1, 20)
        if not ok:
            return False, msg
        if not self._NAME_RE.fullmatch(text):
            return False, "Name may contain only Chinese or English letters, spaces, '.', ''' and '-'."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; when given it must be a phone number or e-mail."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if "@" in text:
            if not self._EMAIL_RE.fullmatch(text):
                return False, "Invalid e-mail address format."
            return True, ""
        if not self._PHONE_RE.fullmatch(text):
            return False, "Contact must be a phone number (digits, +, -, spaces) or an e-mail address."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        ok, msg = self._length_check(text, "Book ID", 1, 30)
        if not ok:
            return False, msg
        if not self._BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        return self._length_check(text, "Book title", 1, 30)

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._length_check(text, "Author", 1, 20)

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._length_check(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._length_check(text, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date that must be a real calendar date."""
        text = self._text(value).strip()
        if not text:
            return False, "Date is required (format YYYY-MM-DD)."
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Use the YYYY-MM-DD format with a real calendar date."
        if not 1000 <= parsed.year <= 2100:
            return False, "Date year must be between 1000 and 2100."
        return True, ""

    def validate_stock(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Stock quantity is required."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity must be non-negative."
        if number > MAX_STOCK_QUANTITY:
            return False, f"Stock quantity must not exceed {MAX_STOCK_QUANTITY}."
        return True, ""

    def validate_text(self, value, field, min_len, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        return self._length_check(text, field, min_len, max_len)


validator = Validator()
