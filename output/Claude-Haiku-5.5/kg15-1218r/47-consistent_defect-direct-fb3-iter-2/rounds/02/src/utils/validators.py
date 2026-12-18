"""Input validation helpers used by services and the command-line interface.

Functions are available both at module level and through the ``validator`` object.
"""

import re
from datetime import datetime

STUDENT_ID_MAX = 30
PASSWORD_MIN = 6
PASSWORD_MAX = 40
STOCK_MAX = 100000

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,29}")
_STOCK_RE = re.compile(r"\d+")
_FORBIDDEN_TEXT_CHARS = set('<>;"\\`|{}')


def _clean(value):
    if value is None:
        return ""
    return str(value).strip()


def _raw(value):
    """Return the value as a string without stripping whitespace."""
    if value is None:
        return ""
    return str(value)


def validate_text(value, field, max_length, required=True):
    """Generic text check: length, control characters and forbidden symbols."""
    text = _clean(value)
    if not text:
        if required:
            return False, f"{field} cannot be empty."
        return True, ""
    if len(text) > max_length:
        return False, f"{field} cannot exceed {max_length} characters (got {len(text)})."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        return False, f"{field} contains illegal control characters."
    bad = sorted({ch for ch in text if ch in _FORBIDDEN_TEXT_CHARS})
    if bad:
        return False, f"{field} contains illegal symbols: {' '.join(bad)}"
    return True, ""


def validate_student_id(value):
    text = _raw(value)
    if text.strip() == "":
        return False, "Student ID cannot be empty."
    if len(text) > STUDENT_ID_MAX:
        return False, f"Student ID cannot exceed {STUDENT_ID_MAX} characters."
    if not _STUDENT_ID_RE.fullmatch(text):
        return False, "Student ID may only contain letters and digits (no spaces or special characters)."
    return True, ""


def validate_password(value):
    text = _raw(value)
    if text.strip() == "":
        return False, "Password cannot be empty."
    if len(text) < PASSWORD_MIN:
        return False, f"Password must be at least {PASSWORD_MIN} characters."
    if len(text) > PASSWORD_MAX:
        return False, f"Password cannot exceed {PASSWORD_MAX} characters."
    return True, ""


def validate_name(value):
    text = _clean(value)
    if not text:
        return False, "Name cannot be empty."
    if len(text) > 20:
        return False, "Name cannot exceed 20 characters."
    if not _NAME_RE.fullmatch(text):
        return False, "Name may only contain Chinese characters, letters, spaces, dots, hyphens or apostrophes."
    return True, ""


def validate_contact(value):
    """Contact is optional; when given it must be a phone number or e-mail address."""
    text = _clean(value)
    if not text:
        return True, ""
    if len(text) > 30:
        return False, "Contact cannot exceed 30 characters."
    if _EMAIL_RE.fullmatch(text) or _PHONE_RE.fullmatch(text):
        return True, ""
    return False, "Contact must be a valid phone number or e-mail address."


def validate_date(value):
    """Validate a YYYY-MM-DD date string (no surrounding whitespace allowed)."""
    text = _raw(value)
    if text.strip() == "":
        return False, "Date cannot be empty. Use the format YYYY-MM-DD."
    if not _DATE_RE.fullmatch(text):
        return False, "Invalid date format. Use YYYY-MM-DD."
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        return False, f"'{text}' is not a valid calendar date."
    return True, ""


def validate_optional_date(value):
    if not _clean(value):
        return True, ""
    return validate_date(value)


def validate_book_id(value):
    text = _clean(value)
    if not text:
        return False, "Book ID cannot be empty."
    if len(text) > 30:
        return False, "Book ID cannot exceed 30 characters."
    if not _BOOK_ID_RE.fullmatch(text):
        return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
    return True, ""


def validate_book_title(value):
    return validate_text(value, "Book title", 30)


def validate_author(value):
    return validate_text(value, "Author", 20)


def validate_category(value):
    return validate_text(value, "Category", 10, required=False)


def validate_publisher(value):
    return validate_text(value, "Publisher", 30, required=False)


def validate_stock(value):
    """Stock must be a non-negative whole number; blank means 0."""
    text = _clean(value)
    if text == "":
        return True, ""
    if not _STOCK_RE.fullmatch(text):
        return False, "Stock quantity must be a non-negative whole number."
    if int(text) > STOCK_MAX:
        return False, f"Stock quantity cannot exceed {STOCK_MAX}."
    return True, ""


class Validator:
    """Object interface to the validation helpers (utils.validators.validator)."""

    validate_text = staticmethod(validate_text)
    validate_student_id = staticmethod(validate_student_id)
    validate_password = staticmethod(validate_password)
    validate_name = staticmethod(validate_name)
    validate_contact = staticmethod(validate_contact)
    validate_date = staticmethod(validate_date)
    validate_optional_date = staticmethod(validate_optional_date)
    validate_book_id = staticmethod(validate_book_id)
    validate_book_title = staticmethod(validate_book_title)
    validate_author = staticmethod(validate_author)
    validate_category = staticmethod(validate_category)
    validate_publisher = staticmethod(validate_publisher)
    validate_stock = staticmethod(validate_stock)


validator = Validator()
