"""Input validation rules used by menus and services."""
import re
from datetime import datetime

FORBIDDEN_CHARS = set("<>\"'`;\\")
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


class Validator:
    """Validation helpers. Each returns a tuple (is_valid, error_message)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$", re.ASCII)
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-_.]+$", re.ASCII)
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$", re.ASCII)
    QUANTITY_RE = re.compile(r"^\d+$", re.ASCII)
    TEL_RE = re.compile(r"^[A-Za-z0-9+@._\-() ]+$", re.ASCII)

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, min_len, max_len):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters."
        if any(ch in FORBIDDEN_CHARS or ord(ch) < 32 for ch in text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def _check_optional_text(self, value, label, min_len, max_len):
        if not self._text(value):
            return True, ""
        return self._check_text(value, label, min_len, max_len)

    # ----- user fields ------------------------------------------------------------
    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, (f"Password is too short: it must be between {PASSWORD_MIN_LENGTH} "
                           f"and {PASSWORD_MAX_LENGTH} characters.")
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, (f"Password is too long: it must be between {PASSWORD_MIN_LENGTH} "
                           f"and {PASSWORD_MAX_LENGTH} characters.")
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_tel(self, value):
        ok, msg = self._check_optional_text(value, "Contact", 1, 30)
        if not ok or not self._text(value):
            return ok, msg
        if not self.TEL_RE.match(self._text(value)):
            return False, "Contact must be a phone number or an e-mail address."
        return True, ""

    # ----- book fields ------------------------------------------------------------
    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_optional_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_optional_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate a required YYYY-MM-DD date."""
        text = self._text(value)
        if not self.DATE_RE.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "The date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not self._text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not self.QUANTITY_RE.match(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 1_000_000:
            return False, "Quantity is unreasonably large (maximum 1000000)."
        return True, ""

    def validate_search_keyword(self, value):
        return self._check_text(value, "Keyword", 1, 30)


validator = Validator()
