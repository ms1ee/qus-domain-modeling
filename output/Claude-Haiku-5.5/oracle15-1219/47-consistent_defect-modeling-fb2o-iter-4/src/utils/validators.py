"""Input validation rules for user and book data."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .\-]*")
    TEXT_RE = re.compile(r"[^\x00-\x1f\x7f]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    TEL_RE = re.compile(
        r"\+?[0-9][0-9\- ]{4,28}[0-9]|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
    )
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_RE = re.compile(r"[0-9]{1,9}")

    PASSWORD_MIN = 6
    PASSWORD_MAX = 32  # matches the 32-character MD5 storage column and §3.2.1

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_text(self, value, field, max_len, pattern=None):
        text = self._text(value)
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, f"{field} contains invalid characters."
        return True, ""

    def validate_optional_text(self, value, field, max_len, pattern=None):
        if self._text(value) == "":
            return True, ""
        return self.validate_text(value, field, max_len, pattern)

    def validate_student_id(self, value):
        """Student ID: 1-20 letters/digits, no special characters."""
        return self.validate_text(value, "Student ID", 20, self.STUDENT_ID_RE)

    def validate_password(self, value):
        """Password: 6-32 characters; whitespace-only values count as empty."""
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters."
        if len(raw) > self.PASSWORD_MAX:
            return False, f"Password cannot exceed {self.PASSWORD_MAX} characters."
        return True, ""

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese or English letters."""
        return self.validate_text(value, "Name", 20, self.NAME_RE)

    def validate_tel(self, value):
        """Contact: optional phone number or email, up to 30 characters."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_date(self, value):
        """Date must be YYYY-MM-DD and a real calendar date."""
        text = self._text(value)
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        """Book ID: 1-30 letters, digits or hyphens (ISBN recommended)."""
        return self.validate_text(value, "Book ID", 30, self.BOOK_ID_RE)

    def validate_book_title(self, value):
        return self.validate_text(value, "Title", 30, self.TEXT_RE)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20, self.TEXT_RE)

    def validate_category(self, value):
        return self.validate_optional_text(value, "Category", 10, self.TEXT_RE)

    def validate_publisher(self, value):
        return self.validate_optional_text(value, "Publisher", 30, self.TEXT_RE)

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.INT_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
