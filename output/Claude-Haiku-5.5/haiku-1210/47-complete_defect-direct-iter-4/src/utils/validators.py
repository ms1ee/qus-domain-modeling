"""Input validation rules for user-supplied data."""
import re
from datetime import datetime


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    UNSAFE_TEXT_RE = re.compile(r"[\x00-\x1f\x7f<>;]")

    @staticmethod
    def _to_text(value):
        return "" if value is None else str(value)

    def _check_text(self, value, label, max_len):
        text = self._to_text(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} is too long (max {max_len} characters)."
        if self.UNSAFE_TEXT_RE.search(text):
            return False, f"{label} contains unsupported characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._to_text(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID is too long (max 20 characters)."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = self._to_text(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) > 64:
            return False, "Password is too long (max 64 characters)."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(self._to_text(value).strip()):
            return False, "Name may contain only Chinese/English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._to_text(value).strip()
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact is too long (max 30 characters)."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._to_text(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (max 30 characters)."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30)

    def validate_search_keyword(self, value):
        return self._check_text(value, "Keyword", 30)

    def validate_date(self, value):
        text = self._to_text(value).strip()
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value, label="Value"):
        text = self._to_text(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, f"{label} must be a whole number."
        if number < 0:
            return False, f"{label} cannot be negative."
        if number > 1000000:
            return False, f"{label} is too large (max 1000000)."
        return True, ""


validator = Validator()
