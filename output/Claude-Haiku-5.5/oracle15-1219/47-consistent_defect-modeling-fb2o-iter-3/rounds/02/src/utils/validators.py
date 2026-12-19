"""Input validation rules. Every validator returns (bool valid, str error)."""
import re
from datetime import datetime
from typing import Any, Tuple

Result = Tuple[bool, str]


def is_blank(value: Any) -> bool:
    """True when the value is None or contains only whitespace."""
    return value is None or str(value).strip() == ""


def _has_illegal_chars(text: str) -> bool:
    """Control characters and angle brackets are rejected in free text."""
    return any(ord(ch) < 32 or ch in "<>" for ch in text)


def _check_text(value, field: str, max_len: int) -> Result:
    if is_blank(value):
        return False, f"{field} cannot be empty."
    text = str(value).strip()
    if len(text) > max_len:
        return False, f"{field} cannot exceed {max_len} characters."
    if _has_illegal_chars(text):
        return False, f"{field} contains illegal characters."
    return True, ""


class Validator:
    """Collection of input validation rules."""

    PASSWORD_MIN = 6
    PASSWORD_MAX = 32  # matches the Password VARCHAR(32) column and PRD section 3.2.1

    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
    _TEL_RE = re.compile(
        r"(\+?\d[\d \-]{3,28}\d|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _STOCK_RE = re.compile(r"\d+")

    def validate_student_id(self, value) -> Result:
        """Student ID: 1-20 characters, letters and digits only."""
        if is_blank(value):
            return False, "Student ID cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value) -> Result:
        """Name: 1-20 characters, Chinese or English letters."""
        if is_blank(value):
            return False, "Name cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self._NAME_RE.fullmatch(text):
            return False, "Name must start with a letter and may only contain letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_password(self, value) -> Result:
        """Password: 6-32 characters. Empty or whitespace-only passwords are rejected."""
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters."
        if len(text) > self.PASSWORD_MAX:
            return False, f"Password cannot exceed {self.PASSWORD_MAX} characters."
        return True, ""

    def validate_tel(self, value) -> Result:
        """Contact: 1-30 characters, phone number or e-mail address."""
        if is_blank(value):
            return False, "Contact information cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self._TEL_RE.fullmatch(text):
            return False, "Contact must be a valid phone number or e-mail address."
        return True, ""

    def validate_book_id(self, value) -> Result:
        """Book ID: 1-30 characters, letters, digits, hyphen, underscore or dot (ISBN style)."""
        if is_blank(value):
            return False, "Book ID cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self._BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value) -> Result:
        """Book title: 1-30 characters."""
        return _check_text(value, "Book title", 30)

    def validate_author(self, value) -> Result:
        """Author: 1-20 characters."""
        return _check_text(value, "Author", 20)

    def validate_category(self, value) -> Result:
        """Category: 1-10 characters."""
        return _check_text(value, "Category", 10)

    def validate_publisher(self, value) -> Result:
        """Publisher: 1-30 characters."""
        return _check_text(value, "Publisher", 30)

    def validate_date(self, value) -> Result:
        """Date: strictly YYYY-MM-DD and a real calendar date."""
        if is_blank(value):
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self._DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_stock(self, value) -> Result:
        """Stock quantity: non-negative integer."""
        if is_blank(value):
            return False, "Stock quantity cannot be empty."
        text = str(value).strip()
        if not self._STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
