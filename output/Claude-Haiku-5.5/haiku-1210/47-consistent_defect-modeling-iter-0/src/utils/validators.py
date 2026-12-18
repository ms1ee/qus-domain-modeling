"""Input validation for user and book data and business fields."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Optional, Tuple

Result = Tuple[bool, str]

_FORBIDDEN_CHARS = set("<>\\`")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z \-.'\u00b7]{0,19}")
_TEL_RE = re.compile(
    r"\+?[0-9\- ()]{1,30}|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
)
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class Validator:
    """Validates user input before it reaches the services."""

    def _text(self, value: Optional[str], label: str, min_len: int, max_len: int,
              required: bool = True) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters."
        if any(ord(ch) < 32 or ch in _FORBIDDEN_CHARS for ch in text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters or spaces)."
        return True, ""

    def validate_password(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_tel(self, value: Optional[str], required: bool = False) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, "Contact information cannot be empty."
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not _TEL_RE.fullmatch(text):
            return False, "Contact must be a phone number or an e-mail address."
        return True, ""

    def validate_book_id(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value: Optional[str]) -> Result:
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value: Optional[str]) -> Result:
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value: Optional[str], required: bool = False) -> Result:
        return self._text(value, "Category", 1, 10, required)

    def validate_publisher(self, value: Optional[str], required: bool = False) -> Result:
        return self._text(value, "Publisher", 1, 30, required)

    def validate_date(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty."
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value: Optional[str]) -> Result:
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value) -> Result:
        text = "" if value is None else str(value).strip()
        if text == "":
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 100000:
            return False, "Stock quantity is unreasonably large (maximum 100000)."
        return True, ""


validator = Validator()
