"""Input validation rules for user, book and circulation data."""
import re

from utils.dateutils import parse_date

DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9_\-]+")
TEL_PATTERN = re.compile(r"[A-Za-z0-9+\-()@. ]+")
STOCK_PATTERN = re.compile(r"[0-9]+")
NAME_EXTRA_CHARS = set(" .-'\u00b7")
MAX_STOCK = 100000
MAX_PASSWORD_LENGTH = 64


class Validator:
    """Validates user-supplied values before they reach the services or database."""

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, f"{field} contains illegal control characters."
        if not (min_len <= len(text) <= max_len):
            return False, f"{field} must be {min_len}-{max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        ok, err = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, err
        if not STUDENT_ID_PATTERN.fullmatch(str(value).strip()):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        if len(str(value)) > MAX_PASSWORD_LENGTH:
            return False, f"Password is too long (max {MAX_PASSWORD_LENGTH} characters)."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, err
        text = str(value).strip()
        if not all(ch.isalpha() or ch in NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value, required=False):
        ok, err = self._check_text(value, "Contact", 1, 30, required=required)
        if not ok:
            return ok, err
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if not TEL_PATTERN.fullmatch(text):
            return False, "Contact may only contain letters, digits and + - ( ) @ . or spaces."
        return True, ""

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not DATE_PATTERN.fullmatch(text) or parse_date(text) is None:
            return False, "Invalid date. Use the format YYYY-MM-DD."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not BOOK_ID_PATTERN.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits, hyphens and underscores."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity is too large (max {MAX_STOCK})."
        return True, ""


validator = Validator()
