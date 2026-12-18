"""Input validation helpers for users, books, dates and quantities."""
import datetime
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID = re.compile(r"^[A-Za-z0-9]+$")
_NAME = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_BOOK_ID = re.compile(r"^[A-Za-z0-9\-_]+$")
_TEL = re.compile(r"^\+?[0-9A-Za-z\-() .@]+$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DIGITS = re.compile(r"^\d+$")


class Validator:
    @staticmethod
    def _check_length(value, label, min_len, max_len):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, f"{label} cannot be empty."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters long."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_length(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not _STUDENT_ID.match(str(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        return self._check_length(value, "Password", 6, 32)

    def validate_name(self, value):
        ok, msg = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not _NAME.match(str(value)):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not _BOOK_ID.match(str(value)):
            return False, "Book ID may only contain letters, digits, hyphens and underscores."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_length(value, "Publisher", 1, 30)

    def validate_tel(self, value):
        ok, msg = self._check_length(value, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if not _TEL.match(str(value)):
            return False, "Contact may only contain digits, letters, spaces and the symbols + - ( ) . @"
        return True, ""

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date string."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty."
        if not _DATE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value, label="Quantity"):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if not _DIGITS.match(text):
            return False, f"{label} must be a non-negative integer."
        if int(text) > 1000000:
            return False, f"{label} is too large (maximum 1000000)."
        return True, ""


validator = Validator()
