"""Input validation rules shared by the CLI and the service layer."""
import re
from datetime import datetime

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_NAME = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_BOOK_ID = re.compile(r"[A-Za-z0-9_\-]+")
_STUDENT_ID = re.compile(r"[A-Za-z0-9_]+")
_PHONE = re.compile(r"\+?\d[\d\- ]{4,28}\d")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_STOCK = re.compile(r"\d{1,7}")

STUDENT_ID_MAX_LEN = 20


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_text(text, max_len, label):
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        if _CONTROL.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID must be at least 4 characters long."
        if len(text) > STUDENT_ID_MAX_LEN:
            return False, f"Student ID must not exceed {STUDENT_ID_MAX_LEN} characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may only contain letters, digits and underscores."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must not exceed 20 characters."
        if not _NAME.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password must not exceed 32 characters."
        if any(ch.isspace() for ch in text):
            return False, "Password must not contain spaces."
        return True, ""

    def validate_contact(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must not exceed 30 characters."
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may only contain letters, digits, underscores and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Title cannot be empty."
        return self._check_text(text, 30, "Title")

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._check_text(text, 20, "Author")

    def validate_optional_text(self, value, max_len, label):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_text(text, max_len, label)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty."
        if not _DATE.fullmatch(text):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number (up to 7 digits)."
        return True, ""


validator = Validator()
