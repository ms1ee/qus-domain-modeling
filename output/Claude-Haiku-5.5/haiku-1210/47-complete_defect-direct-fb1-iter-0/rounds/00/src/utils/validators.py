"""Input validation rules. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

from config.settings import MAX_INPUT_LENGTH

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
_TEL_RE = re.compile(r"[0-9A-Za-z+\-()@. ]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_RE = re.compile(r"\d{1,9}")


class Validator:
    """Validation rules for user, book, circulation and free-text input."""

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > MAX_INPUT_LENGTH:
            return False, f"{field} input is too long."
        if _CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal characters."
        if not (min_len <= len(text) <= max_len):
            return False, f"{field} must be {min_len}-{max_len} characters long."
        return True, ""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        ok, error = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, error
        if not _STUDENT_ID_RE.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if text.strip() == "":
            return False, "Password cannot consist only of whitespace."
        if len(text) > 64:
            return False, "Password is too long (maximum 64 characters)."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not _NAME_RE.fullmatch(self._text(value)):
            return False, "Name may contain only Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        ok, error = self._check_text(value, "Contact", 1, 30, required=False)
        if not ok or self._text(value) == "":
            return ok, error
        if not _TEL_RE.fullmatch(self._text(value)):
            return False, "Contact may contain only digits, letters and + - ( ) @ . or spaces."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not _BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        text = self._text(value)
        if not _DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, field="Value"):
        text = self._text(value)
        if not _INT_RE.fullmatch(text):
            return False, f"{field} must be a non-negative integer."
        return True, ""

    def validate_search_text(self, value):
        return self._check_text(value, "Search keyword", 1, MAX_INPUT_LENGTH)


validator = Validator()
