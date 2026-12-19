"""Input validation rules shared by all layers."""
import re
from datetime import datetime

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
_NAME_RE = re.compile(r"^[\w\s.\-'·]+$")
_TEL_RE = re.compile(r"^[0-9A-Za-z+\-\s().@_]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$", re.ASCII)
_STOCK_RE = re.compile(r"^\d{1,9}$", re.ASCII)
_HAS_LETTER_RE = re.compile(r"[A-Za-z]")
_HAS_DIGIT_RE = re.compile(r"[0-9]")

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 64


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    @staticmethod
    def _text(value):
        if value is None:
            return ""
        return str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password strength: non-empty, at least 8 characters, containing both letters and digits."""
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if not text.strip():
            return False, "Password cannot consist only of spaces."
        if text != text.strip():
            return False, "Password cannot start or end with spaces."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        if _CONTROL_RE.search(text):
            return False, "Password contains invalid control characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too weak. It must be at least {PASSWORD_MIN_LENGTH} characters long."
        if not (_HAS_LETTER_RE.search(text) and _HAS_DIGIT_RE.search(text)):
            return False, "Password is too weak. It must contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not _NAME_RE.match(text):
            return False, "Name may only contain letters (Chinese or English), digits, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not _TEL_RE.match(text):
            return False, "Contact may only contain digits, letters, spaces and + - ( ) . @ _ characters."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be 1-30 characters."
        if _CONTROL_RE.search(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be 1-20 characters."
        if _CONTROL_RE.search(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if _CONTROL_RE.search(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if _CONTROL_RE.search(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the month and day values."
        return True, ""

    def validate_publish_time(self, value):
        """Optional publication date: empty is allowed."""
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
