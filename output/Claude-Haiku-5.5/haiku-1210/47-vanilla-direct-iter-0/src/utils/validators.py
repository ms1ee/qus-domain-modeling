"""Input validation helpers. Every validator returns (is_valid, error_message)."""

import re
from datetime import datetime
from typing import Optional, Tuple

Result = Tuple[bool, str]
OK: Result = (True, "")


class Validator:
    """Validation rules for user, book and circulation input."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\-() ]{4,28}[0-9]$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_RE = re.compile(r"^[0-9]+$")
    PRINTABLE_RE = re.compile(r"^[^\x00-\x1f\x7f]+$")

    @staticmethod
    def _text(value, label, min_len, max_len, required=True, pattern=None, printable=False) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return (False, f"{label} cannot be empty.") if required else OK
        if not (min_len <= len(text) <= max_len):
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if pattern is not None and not pattern.match(text):
            return False, f"{label} contains invalid characters."
        if printable and not Validator.PRINTABLE_RE.match(text):
            return False, f"{label} contains control characters."
        return OK

    def validate_student_id(self, value) -> Result:
        return self._text(value, "Student ID", 1, 20, True, self.STUDENT_ID_RE)

    def validate_password(self, value) -> Result:
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if not (6 <= len(text) <= 32):
            return False, "Password must be 6-32 characters long."
        return OK

    def validate_name(self, value) -> Result:
        return self._text(value, "Name", 1, 20, True, self.NAME_RE)

    def validate_tel(self, value) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return OK
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return OK
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value) -> Result:
        return self._text(value, "Book ID", 1, 30, True, self.BOOK_ID_RE)

    def validate_book_name(self, value) -> Result:
        return self._text(value, "Book title", 1, 30, True, printable=True)

    def validate_author(self, value) -> Result:
        return self._text(value, "Author", 1, 20, True, printable=True)

    def validate_category(self, value) -> Result:
        return self._text(value, "Category", 1, 10, False, printable=True)

    def validate_publisher(self, value) -> Result:
        return self._text(value, "Publisher", 1, 30, False, printable=True)

    def validate_keyword(self, value) -> Result:
        return self._text(value, "Search keyword", 1, 30, False, printable=True)

    def validate_date(self, value) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return OK

    def validate_optional_date(self, value) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return OK
        return self.validate_date(text)

    def validate_stock(self, value) -> Result:
        text = "" if value is None else str(value).strip()
        if not self.STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, "Stock quantity is too large (maximum 1000000)."
        return OK


validator = Validator()
