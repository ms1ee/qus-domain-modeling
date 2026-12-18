"""Input validation rules for user, book, circulation and file inputs."""
import datetime
import os
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_ALNUM = re.compile(r"^[A-Za-z0-9]+$")
_BOOK_ID = re.compile(r"^[A-Za-z0-9\-]+$")
_NAME = re.compile(r"^[\w .'\-]+$")
_PHONE = re.compile(r"^\+?[0-9][0-9 \-()]*$")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DIGITS = re.compile(r"^\d+$", re.ASCII)

STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


def parse_non_negative_int(value):
    """Return value as a non-negative int, or None if it is not one."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value >= 0 else None
    text = str(value).strip()
    if _DIGITS.match(text):
        return int(text)
    return None


class Validator:
    """Validation rules. Every method returns (bool valid, str error_message)."""

    # ----- helpers -----
    def _length_check(self, text, label, min_len, max_len):
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        return True, ""

    def _text_field(self, value, label, min_len, max_len, optional=False):
        text = "" if value is None else str(value).strip()
        if not text:
            if optional:
                return True, ""
            return False, f"{label} cannot be empty."
        return self._length_check(text, label, min_len, max_len)

    # ----- user fields -----
    def validate_student_id(self, value):
        """1-20 characters, letters and digits only. Surrounding spaces are not stripped."""
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Student ID cannot be empty."
        ok, msg = self._length_check(text, "Student ID", 1, STUDENT_ID_MAX_LENGTH)
        if not ok:
            return ok, msg
        if not _ALNUM.match(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        """6-32 characters. Blank passwords are rejected; characters are not stripped."""
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must not exceed {PASSWORD_MAX_LENGTH} characters."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._text_field(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not _NAME.match(str(value).strip()):
            return False, "Name may only contain letters, Chinese characters, spaces, '.', '-' and apostrophes."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address, 1-30 characters."""
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        ok, msg = self._length_check(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if _PHONE.match(text) or _EMAIL.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    # ----- book fields -----
    def validate_book_id(self, value):
        ok, msg = self._text_field(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not _BOOK_ID.match(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._text_field(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text_field(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text_field(value, "Category", 1, 10, optional=True)

    def validate_publisher(self, value):
        return self._text_field(value, "Publisher", 1, 30, optional=True)

    def validate_keyword(self, value):
        return self._text_field(value, "Keyword", 1, 30)

    def validate_stock(self, value):
        if parse_non_negative_int(value) is None:
            return False, "Quantity must be a non-negative whole number."
        return True, ""

    # ----- dates -----
    def validate_date(self, value):
        """Required date in YYYY-MM-DD format that is a real calendar date."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty."
        if not _DATE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    # ----- files and answers -----
    def validate_file_path(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "File path cannot be empty."
        if not os.path.isfile(text):
            return False, "File not found. Check the path and try again."
        return True, ""

    def validate_yes_no(self, value):
        text = "" if value is None else str(value).strip().lower()
        if text in ("y", "yes", "n", "no"):
            return True, ""
        return False, "Please answer y or n."


validator = Validator()
