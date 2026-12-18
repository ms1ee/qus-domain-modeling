"""Input validation helpers used by the CLI and the service layer."""
import re
from datetime import datetime

from config.settings import MIN_PASSWORD_LENGTH

_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
_CONTACT_RE = re.compile(r"^[0-9A-Za-z@.+\-() ]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_INT_RE = re.compile(r"^\d{1,9}$")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_UPPER_RE = re.compile(r"[A-Z]")
_LOWER_RE = re.compile(r"[a-z]")
_DIGIT_RE = re.compile(r"[0-9]")


def clean_text(value) -> str:
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


class Validator:
    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be 20 characters or fewer."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > 64:
            return False, "Password must be 64 characters or fewer."
        if _CONTROL_RE.search(text):
            return False, "Password contains invalid control characters."
        if not (_UPPER_RE.search(text) and _LOWER_RE.search(text) and _DIGIT_RE.search(text)):
            return False, ("Password is too weak: it must contain an uppercase letter, "
                           "a lowercase letter and a digit.")
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not _NAME_RE.match(text):
            return False, "Name may only contain Chinese or English letters, spaces, '.', ''' and '-'."
        return True, ""

    def validate_text(self, value, max_len, required=True):
        text = clean_text(value)
        if not text:
            if required:
                return False, "This field is required."
            return True, ""
        if len(text) > max_len:
            return False, f"Must be at most {max_len} characters."
        if _CONTROL_RE.search(text):
            return False, "Contains invalid control characters."
        return True, ""

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_contact(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not _CONTACT_RE.match(text):
            return False, "Contact may only contain phone digits or e-mail characters."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date is required in YYYY-MM-DD format."
        if not _DATE_RE.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not _INT_RE.match(text):
            return False, "Please enter a non-negative whole number."
        return True, ""


validator = Validator()
