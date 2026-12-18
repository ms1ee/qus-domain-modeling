"""Input validation helpers for user-supplied data."""
import re
from datetime import datetime

from config.settings import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_ALNUM_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INT_RE = re.compile(r"[0-9]{1,9}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")


def first_error(results):
    """Return the first error message from a list of (bool, str) results, or None."""
    for ok, message in results:
        if not ok:
            return message
    return None


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class Validator:
    """Validates user input and returns (bool valid, str error)."""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < STUDENT_ID_MIN_LENGTH or len(text) > STUDENT_ID_MAX_LENGTH:
            return False, (f"Student ID must be {STUDENT_ID_MIN_LENGTH}-"
                           f"{STUDENT_ID_MAX_LENGTH} characters long.")
        if not _ALNUM_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if _CONTROL_RE.search(text):
            return False, "Password contains illegal characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters long."
        if not _NAME_RE.fullmatch(text):
            return False, ("Name may only contain letters (English or Chinese), "
                           "spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be at most 30 characters long."
        if _CONTROL_RE.search(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be at most 20 characters long."
        if _CONTROL_RE.search(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must be at most 10 characters long."
        if _CONTROL_RE.search(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be at most 30 characters long."
        if _CONTROL_RE.search(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters long."
        if not (_PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text)):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_date(self, value):
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = _text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not _INT_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number (up to 9 digits)."
        return True, ""

    def validate_search_keyword(self, value):
        text = _text(value)
        if not text:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword must be at most 30 characters long."
        if _CONTROL_RE.search(text):
            return False, "Keyword contains illegal characters."
        return True, ""

    def validate_file_path(self, value):
        text = _text(value)
        if not text:
            return False, "File path cannot be empty."
        if len(text) > 260:
            return False, "File path is too long."
        if _CONTROL_RE.search(text):
            return False, "File path contains illegal characters."
        return True, ""


def password_strength(value) -> str:
    """Return 'weak', 'medium' or 'strong' as an advisory indicator."""
    text = "" if value is None else str(value)
    score = 0
    if len(text) >= 8:
        score += 1
    if len(text) >= 12:
        score += 1
    if re.search(r"[A-Za-z]", text) and re.search(r"[0-9]", text):
        score += 1
    if re.search(r"[^A-Za-z0-9]", text):
        score += 1
    if score <= 1:
        return "weak"
    if score <= 2:
        return "medium"
    return "strong"


validator = Validator()
