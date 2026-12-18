"""Input validation for user and book data."""
import re
from datetime import datetime

ILLEGAL_CHARS = re.compile(r"[<>\"';\\`]")
CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


class Validator:
    def _text(self, value):
        return "" if value is None else str(value).strip()

    def _check_free_text(self, text, label, min_len, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if CONTROL_CHARS.search(text) or ILLEGAL_CHARS.search(text):
            return False, f"{label} contains illegal characters (< > \" ' ; \\ `)."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if PHONE_RE.fullmatch(text) or EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_free_text(self._text(value), "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_free_text(self._text(value), "Author", 1, 20)

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_free_text(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._check_free_text(text, "Publisher", 1, 30)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not self._text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d{1,7}", text):
            return False, "Stock quantity must be a non-negative integer (up to 7 digits)."
        return True, ""


validator = Validator()
