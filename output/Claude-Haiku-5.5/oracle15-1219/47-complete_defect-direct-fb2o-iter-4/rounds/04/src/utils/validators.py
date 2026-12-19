"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

MAX_INPUT_LENGTH = 200
MIN_PASSWORD_LENGTH = 8

_FORBIDDEN_CHARS = re.compile(r"[<>{}\[\]\\|\"`;$^*=%\x00-\x1f\x7f]")
_ALNUM = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
_CONTACT = re.compile(r"[A-Za-z0-9@._+\-() ]+")
_DATE_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}")
_HAS_WORD_CHAR = re.compile(r"[^\W_]")
_HAS_UPPER = re.compile(r"[A-Z]")
_HAS_LOWER = re.compile(r"[a-z]")
_HAS_DIGIT = re.compile(r"\d")


class Validator:
    @staticmethod
    def _normalize(value):
        if value is None:
            return ""
        return str(value).strip()

    def _check_text(self, value, label, min_len, max_len, optional=False):
        text = self._normalize(value)
        if not text:
            return (True, "") if optional else (False, f"{label} cannot be empty.")
        if len(text) > MAX_INPUT_LENGTH:
            return False, f"{label} input is too long."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if _FORBIDDEN_CHARS.search(text):
            return False, f"{label} contains illegal characters or special symbols."
        if not _HAS_WORD_CHAR.search(text):
            return False, f"{label} must contain letters or digits."
        return True, ""

    def validate_student_id(self, value):
        text = self._normalize(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not _ALNUM.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password strength check for registration and password changes."""
        if value is None or not str(value).strip():
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: use at least {MIN_PASSWORD_LENGTH} characters."
        if not (_HAS_UPPER.search(text) and _HAS_LOWER.search(text) and _HAS_DIGIT.search(text)):
            return False, "Password is too weak: it must contain uppercase letters, lowercase letters and digits."
        return True, ""

    def validate_date(self, value):
        text = self._normalize(value)
        if not text:
            return False, "Date cannot be empty. Use the YYYY-MM-DD format."
        if not _DATE_SHAPE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD, e.g. 2024-05-31."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Use a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_optional_date(self, value):
        if not self._normalize(value):
            return True, ""
        return self.validate_date(value)

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_contact(self, value):
        text = self._normalize(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not _CONTACT.fullmatch(text):
            return False, "Contact may only contain letters, digits and . _ + - @ ( ) spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._normalize(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, optional=True)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, optional=True)

    def validate_quantity(self, value):
        text = self._normalize(value)
        if not text:
            return False, "Quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Quantity must be a whole number."
        if number < 0:
            return False, "Quantity cannot be negative."
        if number > 1000000:
            return False, "Quantity is too large."
        return True, ""


validator = Validator()
