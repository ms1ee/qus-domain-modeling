"""Input validation helpers. Every validator returns (is_valid, error_message)."""

import re
from datetime import datetime

from config.settings import DATE_FORMAT

VALID = (True, "")


class Validator:
    """Format and length validation for user and book data."""

    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z ]*")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
    _FORBIDDEN_RE = re.compile(r"[\x00-\x1f\x7f<>]")
    _PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]*[0-9]")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _DIGITS_RE = re.compile(r"\d+")

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def _check_length(self, text, field, max_len):
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        return VALID

    def validate_student_id(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Student ID", 20)
        if not ok:
            return ok, msg
        if not self._STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return VALID

    def validate_name(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Name", 20)
        if not ok:
            return ok, msg
        if not self._NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, English letters and spaces."
        return VALID

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw:
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 32:
            return False, "Password cannot exceed 32 characters."
        return VALID

    def validate_tel(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Contact", 30)
        if not ok:
            return ok, msg
        if self._PHONE_RE.fullmatch(text) or self._EMAIL_RE.fullmatch(text):
            return VALID
        return False, "Contact must be a phone number or an e-mail address."

    def validate_book_id(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Book ID", 30)
        if not ok:
            return ok, msg
        if not self._BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return VALID

    def validate_book_name(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Book title", 30)
        if not ok:
            return ok, msg
        if self._FORBIDDEN_RE.search(text):
            return False, "Book title contains illegal characters."
        return VALID

    def validate_author(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Author", 20)
        if not ok:
            return ok, msg
        if self._FORBIDDEN_RE.search(text):
            return False, "Author name contains illegal characters."
        return VALID

    def validate_category(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Category", 10)
        if not ok:
            return ok, msg
        if self._FORBIDDEN_RE.search(text):
            return False, "Category contains illegal characters."
        return VALID

    def validate_publisher(self, value):
        text = self._text(value)
        ok, msg = self._check_length(text, "Publisher", 30)
        if not ok:
            return ok, msg
        if self._FORBIDDEN_RE.search(text):
            return False, "Publisher contains illegal characters."
        return VALID

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self._DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return VALID

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self._DIGITS_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is too large."
        return VALID


validator = Validator()
