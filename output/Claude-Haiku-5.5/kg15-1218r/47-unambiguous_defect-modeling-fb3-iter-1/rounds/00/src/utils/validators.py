"""Input validation rules used by the command line and services."""
import re
from datetime import datetime

FORBIDDEN_TEXT_CHARS = set("<>`\\")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    STOCK_RE = re.compile(r"\d{1,7}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (minimum 4 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (maximum 10 characters)."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(text) > 20:
            return False, "Password is too long (maximum 20 characters)."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_text(self, value, label, max_len, min_len=1, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} is too short (minimum {min_len} characters)."
        if len(text) > max_len:
            return False, f"{label} is too long (maximum {max_len} characters)."
        if CONTROL_CHARS_RE.search(text) or any(ch in FORBIDDEN_TEXT_CHARS for ch in text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self.validate_text(value, "Name", 20)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(self._text(value)):
            return False, "Name may contain only Chinese characters, English letters, spaces, dots or hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information is too long (maximum 30 characters)."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = self._text(value)
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. The calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if not self.STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
