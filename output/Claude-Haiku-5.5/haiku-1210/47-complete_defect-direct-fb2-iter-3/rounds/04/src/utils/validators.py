"""Input validation helpers for the CLI and the service layer."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    TEL_PATTERN = re.compile(r"[A-Za-z0-9+\-\s()@._]+")
    QUANTITY_PATTERN = re.compile(r"\d+")
    NAME_EXTRA_CHARS = " .-'\u00b7"
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_MAX_LENGTH = 64

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_text(value, field, max_len, required=True):
        if not value:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(value) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if any(not ch.isprintable() for ch in value):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        v = self._text(value)
        if not v:
            return False, "Student ID cannot be empty."
        if len(v) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(v):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) < self.PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {self.PASSWORD_MIN_LENGTH} characters long."
        if len(raw) > self.PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {self.PASSWORD_MAX_LENGTH} characters."
        if not any(ch.islower() for ch in raw):
            return False, "Password must contain a lowercase letter."
        if not any(ch.isupper() for ch in raw):
            return False, "Password must contain an uppercase letter."
        if not any(ch.isdigit() for ch in raw):
            return False, "Password must contain a digit."
        return True, ""

    def validate_name(self, value):
        v = self._text(value)
        if not v:
            return False, "Name cannot be empty."
        if len(v) > 20:
            return False, "Name must be at most 20 characters."
        if any(not (ch.isalpha() or ch in self.NAME_EXTRA_CHARS) for ch in v):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_book_id(self, value):
        v = self._text(value)
        if not v:
            return False, "Book ID cannot be empty."
        if len(v) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(v):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(self._text(value), "Book title", 30)

    def validate_author(self, value):
        return self._check_text(self._text(value), "Author", 20)

    def validate_category(self, value):
        return self._check_text(self._text(value), "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(self._text(value), "Publisher", 30, required=False)

    def validate_tel(self, value):
        v = self._text(value)
        if not v:
            return True, ""
        if len(v) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_PATTERN.fullmatch(v):
            return False, "Contact may only contain letters, digits, spaces and + - ( ) @ . _"
        return True, ""

    def validate_date(self, value):
        v = self._text(value)
        if not self.DATE_PATTERN.fullmatch(v):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_publish_time(self, value):
        """Optional date: empty is allowed."""
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        v = self._text(value)
        if not v:
            return False, "Quantity cannot be empty."
        if not self.QUANTITY_PATTERN.fullmatch(v):
            return False, "Quantity must be a non-negative integer."
        if int(v) > 1000000:
            return False, "Quantity is unreasonably large (maximum 1000000)."
        return True, ""


validator = Validator()
