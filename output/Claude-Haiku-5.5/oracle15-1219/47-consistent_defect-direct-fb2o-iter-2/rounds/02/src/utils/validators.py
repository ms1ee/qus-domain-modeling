"""Input validation rules used by the CLI and the service layer (section 3.2 limits)."""

import datetime
import re

FORBIDDEN_TEXT_CHARS = set('<>;"\\')

STUDENT_ID_MAX_LENGTH = 20
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]*$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{4,28}[0-9]$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")
    DIGITS_RE = re.compile(r"^\d+$")

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if any(ch in FORBIDDEN_TEXT_CHARS or ord(ch) < 32 for ch in text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 characters, letters and digits only."""
        if value is None:
            return False, "Student ID cannot be empty."
        raw = str(value)
        if not raw.strip():
            return False, "Student ID cannot be empty."
        if raw != raw.strip():
            return False, "Student ID cannot contain leading or trailing spaces."
        if len(raw) > STUDENT_ID_MAX_LENGTH:
            return False, f"Student ID cannot exceed {STUDENT_ID_MAX_LENGTH} characters."
        if not self.STUDENT_ID_RE.match(raw):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password: 6-32 characters; whitespace-only passwords count as empty."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        text = self._clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30)

    def validate_contact(self, value):
        text = self._clean(value)
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not (self.PHONE_RE.match(text) or self.EMAIL_RE.match(text)):
            return False, "Contact must be a valid phone number or e-mail address."
        return True, ""

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_RE.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = self._clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.DIGITS_RE.match(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Stock quantity is unreasonably large (maximum 100000)."
        return True, ""


validator = Validator()
