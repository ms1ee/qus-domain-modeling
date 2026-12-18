"""Input validation rules shared by the services and the command-line menus."""
import re
from datetime import datetime


class Validator:
    """Every validation method returns (bool valid, str error_message)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    TEL_RE = re.compile(r"^[0-9A-Za-z+\-() .@]+$")
    INT_RE = re.compile(r"^\d+$")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def validate_length(self, value, label, min_len, max_len, allow_empty=False):
        text = self._text(value)
        if text.strip() == "":
            if allow_empty:
                return True, ""
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, error = self.validate_length(value, "Student ID", 1, 20)
        if not ok:
            return ok, error
        if not self.STUDENT_ID_RE.match(self._text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = self._text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        return self.validate_length(value, "Name", 1, 20)

    def validate_tel(self, value):
        ok, error = self.validate_length(value, "Contact", 1, 30, allow_empty=True)
        if not ok or self._text(value).strip() == "":
            return ok, error
        if not self.TEL_RE.match(self._text(value).strip()):
            return False, "Contact may only contain digits, letters and + - ( ) . @ characters."
        return True, ""

    def validate_book_id(self, value):
        ok, error = self.validate_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, error
        if not self.BOOK_ID_RE.match(self._text(value)):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self.validate_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self.validate_length(value, "Author", 1, 20)

    def validate_category(self, value):
        return self.validate_length(value, "Category", 1, 10, allow_empty=True)

    def validate_publisher(self, value):
        return self.validate_length(value, "Publisher", 1, 30, allow_empty=True)

    def validate_date(self, value):
        text = self._text(value).strip()
        if not self.DATE_RE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        if isinstance(value, bool):
            return False, "Must be a whole number."
        if isinstance(value, int):
            if value < 0:
                return False, "Must be a non-negative whole number."
            return True, ""
        text = self._text(value).strip()
        if not self.INT_RE.match(text):
            return False, "Must be a non-negative whole number."
        return True, ""


validator = Validator()
