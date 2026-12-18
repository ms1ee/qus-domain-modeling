"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import datetime
import re

from config.settings import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    STUDENT_ID_MAX_LENGTH,
    STUDENT_ID_MIN_LENGTH,
)

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    @staticmethod
    def _text(value):
        if value is None:
            return ""
        return str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < STUDENT_ID_MIN_LENGTH:
            return False, f"Student ID must be at least {STUDENT_ID_MIN_LENGTH} characters long."
        if len(text) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID must be at most {STUDENT_ID_MAX_LENGTH} characters long."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 20)
        if not ok:
            return ok, err
        if not re.fullmatch(r"\w[\w .'\-]*", self._text(value)):
            return False, "Name may only contain letters, digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or email address (1-30 characters)."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters long."
        if re.fullmatch(r"\+?[0-9][0-9 ()\-]{4,28}[0-9]", text):
            return True, ""
        if re.fullmatch(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not re.fullmatch(r"[A-Za-z0-9\-_.]+", text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        """Validate a YYYY-MM-DD calendar date."""
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date does not exist. Please enter a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = self._text(value)
        if not re.fullmatch(r"[0-9]{1,6}", text):
            return False, "Stock quantity must be a non-negative integer (up to 6 digits)."
        return True, ""


validator = Validator()
