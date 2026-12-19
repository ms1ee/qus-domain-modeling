"""Input validation rules shared by the CLI and the services."""
import re
from datetime import datetime

STUDENT_ID_MAX = 20
PASSWORD_MIN = 6
PASSWORD_MAX = 32


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]*$")
    NAME_RE = re.compile(r"^\w[\w .'\-]*$")
    TEL_RE = re.compile(r"^(\+?\d[\d \-()]*|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    MAX_STOCK = 1000000

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def _length(self, text, label, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        # The raw value is checked: spaces and other special characters are rejected, not stripped.
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Student ID cannot be empty."
        if len(raw) > STUDENT_ID_MAX:
            return False, f"Student ID cannot exceed {STUDENT_ID_MAX} characters."
        if not self.STUDENT_ID_RE.fullmatch(raw):
            return False, "Student ID may only contain letters and digits (no special characters or spaces)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, error = self._length(text, "Name", 20)
        if not ok:
            return False, error
        if not self.NAME_RE.match(text):
            return False, "Name may only contain letters, digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN:
            return False, f"Password must be at least {PASSWORD_MIN} characters long."
        if len(raw) > PASSWORD_MAX:
            return False, f"Password cannot exceed {PASSWORD_MAX} characters."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.TEL_RE.match(text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty (format YYYY-MM-DD)."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        ok, error = self._length(text, "Book ID", 30)
        if not ok:
            return False, error
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._length(self._text(value), "Title", 30)

    def validate_author(self, value):
        return self._length(self._text(value), "Author", 20)

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._length(text, "Category", 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        return self._length(text, "Publisher", 30)

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative whole number."
        if isinstance(value, int):
            if value < 0:
                return False, "Stock quantity cannot be negative."
            if value > self.MAX_STOCK:
                return False, f"Stock quantity is too large (maximum {self.MAX_STOCK})."
            return True, ""
        text = self._text(value)
        if not text or not text.isdigit() or not text.isascii():
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > self.MAX_STOCK:
            return False, f"Stock quantity is too large (maximum {self.MAX_STOCK})."
        return True, ""

    def validate_keyword(self, value):
        text = self._text(value)
        if not text:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword cannot exceed 30 characters."
        if self.CONTROL_RE.search(text):
            return False, "Keyword contains invalid control characters."
        return True, ""


validator = Validator()
