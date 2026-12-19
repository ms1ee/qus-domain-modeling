"""Input validation helpers. Each validator returns (is_valid: bool, error_message: str)."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\w .'\-]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ()]*$")
    EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    MAX_STOCK = 1000000
    MIN_PASSWORD_LENGTH = 6

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _has_control(self, text):
        return bool(self.CONTROL_RE.search(text))

    def _text_field(self, value, label, max_len, required):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self._has_control(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain letters (Chinese or English), digits, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_password(self, value):
        """Password rules: not empty or whitespace-only; at least 6 characters containing
        at least one letter and one digit; at most 64 characters; no control characters."""
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot be empty or contain only spaces."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if self._has_control(text):
            return False, "Password contains illegal control characters."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak. Use at least {self.MIN_PASSWORD_LENGTH} characters."
        if not (re.search(r"[A-Za-z]", text) and re.search(r"[0-9]", text)):
            return False, "Password is too weak. Use both letters and digits."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; when given it must be a phone number or email."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a phone number (digits, +, -, spaces) or an email address."

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._text_field(value, "Book title", 30, True)

    def validate_author(self, value):
        return self._text_field(value, "Author", 20, True)

    def validate_category(self, value):
        return self._text_field(value, "Category", 10, False)

    def validate_publisher(self, value):
        return self._text_field(value, "Publisher", 30, False)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > self.MAX_STOCK:
            return False, f"Stock quantity must not exceed {self.MAX_STOCK}."
        return True, ""


validator = Validator()
