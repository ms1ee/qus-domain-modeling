"""Input validation rules for user-entered data."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


class Validator:
    """Validates user input and returns (bool valid, str error)."""

    def _text(self, value, label, min_len, max_len):
        if value is None:
            return False, f"{label} cannot be empty."
        text = str(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def _optional_text(self, value, label, min_len, max_len):
        if value is None or not str(value).strip():
            return True, ""
        return self._text(value, label, min_len, max_len)

    def validate_student_id(self, value):
        if value is None or not str(value).strip():
            return False, "Student ID cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not re.fullmatch(r"[\w .'\-]+", str(value).strip()):
            return False, "Name may only contain letters (English or Chinese), digits, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        ok, msg = self._text(value, "Contact", 1, 30)
        if not ok:
            return ok, msg
        text = str(value).strip()
        if "@" in text:
            if not re.fullmatch(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", text):
                return False, "Invalid email address format."
            return True, ""
        if not re.fullmatch(r"\+?[0-9][0-9\- ()]*", text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self._text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not re.fullmatch(r"[A-Za-z0-9\-]+", str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._optional_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._optional_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_quantity(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Quantity cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
