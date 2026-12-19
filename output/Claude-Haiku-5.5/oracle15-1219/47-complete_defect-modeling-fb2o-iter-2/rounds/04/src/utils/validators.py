"""Input validation rules shared by the command-line interface and services."""

import re
from datetime import datetime

MAX_STOCK = 1_000_000


def clean_text(value) -> str:
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def parse_non_negative_int(value):
    """Return the value as a non-negative int, or None if it is not one."""
    text = clean_text(value)
    if not text or not (text.isascii() and text.isdigit()):
        return None
    number = int(text)
    if number > MAX_STOCK:
        return None
    return number


class Validator:
    """Validation rules returning (bool valid, str message). Message is empty when valid."""

    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    _TEL_RE = re.compile(r"[0-9A-Za-z+\-()@._ ]+")
    _BOOK_ID_RE = re.compile(r"[0-9A-Za-z\-]+")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    _UPPER_RE = re.compile(r"[A-Z]")
    _LOWER_RE = re.compile(r"[a-z]")
    _DIGIT_RE = re.compile(r"[0-9]")

    def validate_text(self, value, field: str, max_len: int, required: bool = True):
        """Generic text check: non-empty when required, length limit, no control characters."""
        text = clean_text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if self._CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        ok, message = self.validate_text(value, "Name", 20)
        if not ok:
            return ok, message
        if not self._NAME_RE.fullmatch(clean_text(value)):
            return False, "Name may only contain letters, Chinese characters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        """Password strength: not empty or blank, 8-64 characters, with uppercase, lowercase and digit characters."""
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < 8:
            return False, "Password is too weak: it must be at least 8 characters long."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if self._CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if not (self._UPPER_RE.search(text) and self._LOWER_RE.search(text) and self._DIGIT_RE.search(text)):
            return False, "Password is too weak: it must contain uppercase letters, lowercase letters and digits."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if not self._TEL_RE.fullmatch(text):
            return False, "Contact may only contain digits, letters, spaces and + - ( ) @ . _ characters."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self._DATE_RE.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        ok, message = self.validate_text(value, "Book ID", 30)
        if not ok:
            return ok, message
        if not self._BOOK_ID_RE.fullmatch(clean_text(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_stock(self, value):
        if parse_non_negative_int(value) is None:
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
