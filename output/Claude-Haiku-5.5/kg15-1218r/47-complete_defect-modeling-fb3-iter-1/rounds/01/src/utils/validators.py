"""Input validation rules. Every method returns (is_valid: bool, error_message: str)."""

import re
from datetime import date, datetime

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\w .'\-]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TEL_RE = re.compile(r"^[0-9+\-() ]+$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
_INT_RE = re.compile(r"^\d+$")
_LETTER_RE = re.compile(r"[A-Za-z]")
_DIGIT_RE = re.compile(r"\d")


def _text(value):
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        return value.isoformat()
    return "" if value is None else str(value).strip()


class Validator:
    def _check_text(self, value, label, max_len, required=True):
        text = _text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if _CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot consist only of spaces."
        if len(text) < 6:
            return False, "Password is too weak: it must be at least 6 characters long."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if not _LETTER_RE.search(text) or not _DIGIT_RE.search(text):
            return False, "Password is too weak: it should contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if _CONTROL_RE.search(text):
            return False, "Name contains illegal control characters."
        if not _NAME_RE.match(text):
            return False, "Name may only contain letters (English or Chinese), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _TEL_RE.match(text) or _EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a phone number (digits, +, -, spaces) or an e-mail address."

    def validate_text(self, value, label, max_len, required=True):
        return self._check_text(value, label, max_len, required)

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30, required=True)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20, required=True)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2023-09-01)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        return True, ""

    def validate_non_negative_int(self, value):
        if isinstance(value, bool):
            return False, "Quantity must be a whole number greater than or equal to 0."
        if isinstance(value, int):
            number = value
        else:
            text = _text(value)
            if not _INT_RE.match(text):
                return False, "Quantity must be a whole number greater than or equal to 0."
            number = int(text)
        if number < 0:
            return False, "Quantity must be a whole number greater than or equal to 0."
        if number > 1000000:
            return False, "Quantity is too large (maximum 1000000)."
        return True, ""


validator = Validator()
