"""Input validation rules shared by services and the command-line interface."""
import re
from datetime import datetime

_EXTRA_TEXT_CHARS = set(" -_.,:&()'/?!#@+\u00b7\"")
_TEL_PATTERN = re.compile(r"^[0-9A-Za-z+\-() @._]+$")
_BOOK_ID_PATTERN = re.compile(r"^[0-9A-Za-z\-_./]+$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class Validator:
    """Validation methods. Each returns a (bool valid, str error) tuple."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _is_text(value):
        return all(ch.isalnum() or ch in _EXTRA_TEXT_CHARS for ch in value)

    def _check_text(self, value, label, max_len, required=True):
        text = self._clean(value)
        if not text:
            return (False, f"{label} cannot be empty.") if required else (True, "")
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if not self._is_text(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not (text.isascii() and text.isalnum()):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        if len(str(value)) > 64:
            return False, "Password must be at most 64 characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 20)

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if not _TEL_PATTERN.match(text):
            return False, "Contact may contain only digits, letters and + - ( ) @ . _ or spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID_PATTERN.match(text):
            return False, "Book ID may contain only letters, digits, hyphens, underscores, dots and slashes."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the YYYY-MM-DD format."
        if not _DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date. Use a real date in YYYY-MM-DD format."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Quantity must be a non-negative integer."
        if number < 0:
            return False, "Quantity must be a non-negative integer."
        if number > 10_000_000:
            return False, "Quantity is too large."
        return True, ""


validator = Validator()
