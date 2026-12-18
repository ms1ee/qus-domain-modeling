"""Input validation rules shared by the services and the command-line interface.

Every validation method returns a tuple (is_valid, error_message).
"""
import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_ILLEGAL_CHARS = re.compile(r"[<>{}\\;`]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
_NAME = re.compile(r"\w[\w .\-]*", re.UNICODE)
_PHONE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}")
_EMAIL = re.compile(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", re.UNICODE)
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INTEGER = re.compile(r"[0-9]+")
_HAS_UPPER = re.compile(r"[A-Z]")
_HAS_LOWER = re.compile(r"[a-z]")
_HAS_DIGIT = re.compile(r"[0-9]")
_PASSWORD_FORBIDDEN = re.compile(r"[\s'\"<>{}\\;`]")

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64


class Validator:
    def _check_text(self, value, field, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if _CONTROL_CHARS.search(text) or _ILLEGAL_CHARS.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        ok, message = self._check_text(value, "Student ID", 20)
        if not ok:
            return ok, message
        if not _STUDENT_ID.fullmatch(str(value).strip()):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        """Password must be non-empty, 8-64 characters, contain upper-case letters,
        lower-case letters and digits, and must not contain spaces, quotes or illegal symbols."""
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        if _CONTROL_CHARS.search(text) or _PASSWORD_FORBIDDEN.search(text):
            return False, "Password contains illegal characters or spaces."
        if not (_HAS_UPPER.search(text) and _HAS_LOWER.search(text) and _HAS_DIGIT.search(text)):
            return False, "Password is too weak: use upper-case letters, lower-case letters and digits."
        return True, ""

    def validate_name(self, value):
        ok, message = self._check_text(value, "Name", 20)
        if not ok:
            return ok, message
        if not _NAME.fullmatch(str(value).strip()):
            return False, "Name may only contain letters, digits, spaces, dots and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address, up to 30 characters."""
        ok, message = self._check_text(value, "Contact", 30, required=False)
        if not ok:
            return ok, message
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_book_id(self, value):
        ok, message = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, message
        if not _BOOK_ID.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_search_keyword(self, value):
        return self._check_text(value, "Keyword", 30, required=False)

    def validate_date(self, value):
        """Required date in YYYY-MM-DD format that is a real calendar date."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_non_negative_int(self, value):
        text = "" if value is None else str(value).strip()
        if not _INTEGER.fullmatch(text):
            return False, "Must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Value is too large (maximum 1000000)."
        return True, ""


validator = Validator()
