"""Input validation helpers used by services and the command-line interface.

Every validator returns a tuple (bool valid, str error). The error string is
empty when the value is valid.
"""
import datetime
import re

from config.settings import DATE_FORMAT

_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def _clean(value):
    if value is None:
        return ""
    return str(value).strip()


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _check_text(value, field, max_len, required=True):
    text = _clean(value)
    if not text:
        if required:
            return False, f"{field} cannot be empty."
        return True, ""
    if len(text) > max_len:
        return False, f"{field} must be at most {max_len} characters (got {len(text)})."
    if _has_control_chars(text):
        return False, f"{field} contains invalid control characters."
    return True, ""


class Validator:
    @staticmethod
    def validate_student_id(value):
        text = _clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4 or len(text) > 20:
            return False, "Student ID must be 4-20 characters long."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    @staticmethod
    def validate_password(value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 20:
            return False, "Password must not exceed 20 characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain whitespace."
        if _has_control_chars(text):
            return False, "Password contains invalid control characters."
        return True, ""

    @staticmethod
    def validate_name(value):
        ok, msg = _check_text(value, "Name", 20)
        if not ok:
            return ok, msg
        text = _clean(value)
        if not _NAME_RE.match(text):
            return False, "Name may only contain letters (English or Chinese), spaces, dots, apostrophes or hyphens."
        return True, ""

    @staticmethod
    def validate_tel(value):
        ok, msg = _check_text(value, "Contact", 30, required=False)
        if not ok:
            return ok, msg
        text = _clean(value)
        if not text:
            return True, ""
        if not (_PHONE_RE.match(text) or _EMAIL_RE.match(text)):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    @staticmethod
    def validate_book_id(value):
        text = _clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    @staticmethod
    def validate_book_title(value):
        return _check_text(value, "Book title", 30)

    @staticmethod
    def validate_author(value):
        return _check_text(value, "Author", 20)

    @staticmethod
    def validate_category(value):
        return _check_text(value, "Category", 10, required=False)

    @staticmethod
    def validate_publisher(value):
        return _check_text(value, "Publisher", 30, required=False)

    @staticmethod
    def validate_date(value):
        text = _clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid date. Use the format YYYY-MM-DD and a real calendar date."
        return True, ""

    @staticmethod
    def validate_non_negative_int(value):
        text = _clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not re.fullmatch(r"\d{1,9}", text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
