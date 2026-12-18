"""Input validation rules for students, passwords, books, dates and contacts."""
import datetime
import re

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .\-\u00b7]*$")
BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TEL_RE = re.compile(
    r"^(\+?[0-9][0-9\- ]{4,28}[0-9]|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})$"
)


class Validator:
    """Collection of validation methods. Each returns (bool valid, str error)."""

    @staticmethod
    def _check_length(value, field, min_len, max_len):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_length(value, "Student ID", 1, 30)
        if not ok:
            return False, msg
        if not STUDENT_ID_RE.match(str(value).strip()):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not DATE_RE.match(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_length(value, "Name", 1, 20)
        if not ok:
            return False, msg
        if not NAME_RE.match(str(value).strip()):
            return False, "Name may only contain letters, Chinese characters, spaces, dots or hyphens."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return False, msg
        if not BOOK_ID_RE.match(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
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
            return False, msg
        if not TEL_RE.match(str(value).strip()):
            return False, "Contact must be a valid phone number or e-mail address."
        return True, ""

    def validate_non_negative_int(self, value, field="Stock quantity"):
        text = "" if value is None else str(value).strip()
        try:
            number = int(text)
        except ValueError:
            return False, f"{field} must be a non-negative integer."
        if number < 0:
            return False, f"{field} must be a non-negative integer."
        return True, ""


validator = Validator()
