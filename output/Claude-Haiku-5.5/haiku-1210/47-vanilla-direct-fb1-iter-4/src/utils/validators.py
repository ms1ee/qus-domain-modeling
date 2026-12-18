"""Input validation rules. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
_BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
_NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
_TEL_PATTERN = re.compile(r"^\+?[0-9A-Za-z .\-()@_]+$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_QUANTITY_PATTERN = re.compile(r"^\d+$")


class Validator:
    @staticmethod
    def _check_text(value, label, min_len, max_len):
        if not isinstance(value, str):
            return False, f"{label} must be text."
        if min_len > 0 and value.strip() == "":
            return False, f"{label} cannot be empty."
        if len(value) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if len(value) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if _CONTROL_CHARS.search(value):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        if not isinstance(value, str):
            return False, "Student ID must be text."
        if value == "":
            return False, "Student ID cannot be empty."
        if len(value) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_PATTERN.match(value):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if not isinstance(value, str) or value == "":
            return False, "Password cannot be empty."
        if len(value) < 6:
            return False, "Password must be at least 6 characters."
        if len(value) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        ok, message = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, message
        if not _NAME_PATTERN.match(value.strip()):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        ok, message = self._check_text(value, "Contact", 1, 30)
        if not ok:
            return ok, message
        if not _TEL_PATTERN.match(value.strip()):
            return False, "Contact must be a phone number or e-mail address."
        return True, ""

    def validate_book_id(self, value):
        if not isinstance(value, str):
            return False, "Book ID must be text."
        if value == "":
            return False, "Book ID cannot be empty."
        if len(value) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_PATTERN.match(value):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        if not isinstance(value, str) or not _DATE_PATTERN.match(value.strip()):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(value.strip(), "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_quantity(self, value):
        text = "" if value is None else str(value).strip()
        if not _QUANTITY_PATTERN.match(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Quantity is too large (maximum 1000000)."
        return True, ""

    def validate_search_keyword(self, value):
        return self._check_text(value, "Search keyword", 1, 30)

    def validate_file_path(self, value):
        return self._check_text(value, "File path", 1, 260)


validator = Validator()
