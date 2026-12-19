"""Input validation for user, book, and circulation data."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_MIN = 4
    STUDENT_ID_MAX = 12
    PASSWORD_MIN = 6
    PASSWORD_MAX = 32

    _STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    _NAME_RE = re.compile(r"^\w[\w .'\-]*$")
    _TEL_RE = re.compile(r"^[0-9A-Za-z+\-() .@]+$")
    _BOOK_ID_RE = re.compile(r"^[0-9A-Za-z\-]+$")
    _CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    def _length(self, value, field, min_len, max_len):
        text = "" if value is None else str(value).strip()
        if len(text) < min_len:
            if min_len <= 1:
                return False, f"{field} cannot be empty."
            return False, f"{field} must be at least {min_len} characters long."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if self._CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < self.STUDENT_ID_MIN:
            return False, f"Student ID must be at least {self.STUDENT_ID_MIN} characters long."
        if len(text) > self.STUDENT_ID_MAX:
            return False, f"Student ID must not exceed {self.STUDENT_ID_MAX} characters."
        if not self._STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if len(value) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters long."
        if len(value) > self.PASSWORD_MAX:
            return False, f"Password must not exceed {self.PASSWORD_MAX} characters."
        if value != value.strip() or self._CONTROL_RE.search(value):
            return False, "Password cannot start or end with spaces or contain control characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._length(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not self._NAME_RE.match(str(value).strip()):
            return False, "Name may contain letters, digits, spaces, '.', '-' and apostrophes only."
        return True, ""

    def validate_tel(self, value):
        if value is None or not str(value).strip():
            return True, ""
        ok, error = self._length(value, "Contact", 1, 30)
        if not ok:
            return ok, error
        if not self._TEL_RE.match(str(value).strip()):
            return False, "Contact may contain digits, letters, '+', '-', '(', ')', '.', '@' and spaces only."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self._length(value, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not self._BOOK_ID_RE.match(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._length(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._length(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate a date in YYYY-MM-DD format that exists in the calendar."""
        if value is None or not str(value).strip():
            return False, "Date cannot be empty."
        text = str(value).strip()
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Use the format YYYY-MM-DD (e.g. 2024-03-15) with a real calendar date."
        return True, ""

    def validate_non_negative_int(self, value, field="Value", maximum=100000):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, f"{field} must be a whole number."
        if number < 0:
            return False, f"{field} must not be negative."
        if number > maximum:
            return False, f"{field} must not exceed {maximum}."
        return True, ""


validator = Validator()
