"""Input validation rules shared by the CLI and the services."""
import re
from datetime import datetime

_FORBIDDEN_CHARS = re.compile(r"[\x00-\x1f\x7f<>{}\[\]|\\`;]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_NAME = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_TEL = re.compile(r"\+?[0-9A-Za-z._\-\s()@]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
_STOCK = re.compile(r"\d+")

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32  # PRD 3.2.1 data validation rule (matches VARCHAR(32) column)


class Validator:
    """Each method returns (bool valid, str error). The error is empty when valid."""

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if _FORBIDDEN_CHARS.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if raw != raw.strip():
            return False, "Password cannot begin or end with spaces."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
            return False, "Password contains illegal control characters."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not _DATE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not _TEL.fullmatch(text):
            return False, "Contact information must be a phone number or e-mail address."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30, required=True)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20, required=True)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_stock(self, value):
        text = self._text(value)
        if not _STOCK.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is unreasonably large."
        return True, ""


validator = Validator()
