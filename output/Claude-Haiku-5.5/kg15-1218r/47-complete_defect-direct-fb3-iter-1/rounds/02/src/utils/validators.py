"""Input validation helpers used by services and the command-line interface."""
import re
from datetime import datetime

MAX_INPUT_LENGTH = 200

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 50

_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")
_NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]{1,30}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
_EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_UNSAFE_TEXT_RE = re.compile(r"[\x00-\x1f\x7f<>{}\[\];\\]")
_INT_RE = re.compile(r"^\d{1,7}$")


class Validator:
    """Validation rules. Every method returns (bool valid, str error)."""

    def _check_text(self, value, field, max_length, required):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_length:
            return False, f"{field} must be at most {max_length} characters."
        if _UNSAFE_TEXT_RE.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        if not any(ch.isalpha() for ch in text) or not any(ch.isdigit() for ch in text):
            return False, "Password must contain at least one letter and one digit."
        return True, ""

    def validate_name(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not _NAME_RE.match(text):
            return False, ("Name may only contain Chinese or English letters, "
                           "spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_tel(self, value):
        """Optional contact: a phone number or an email address."""
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if _EMAIL_RE.match(text) or _PHONE_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not _DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Enter a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30, True)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20, True)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, False)

    def validate_non_negative_int(self, value):
        if isinstance(value, bool):
            return False, "Value must be a non-negative whole number."
        text = "" if value is None else str(value).strip()
        if not _INT_RE.match(text):
            return False, "Value must be a non-negative whole number (up to 7 digits)."
        return True, ""

    def validate_file_path(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "File path cannot be empty."
        if "\x00" in text or len(text) > 260:
            return False, "Invalid file path."
        return True, ""


validator = Validator()
