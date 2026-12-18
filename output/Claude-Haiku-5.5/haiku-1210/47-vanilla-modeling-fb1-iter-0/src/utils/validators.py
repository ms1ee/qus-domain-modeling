"""Input validation rules for all user-supplied data."""
import re
from datetime import datetime

FORBIDDEN_TEXT_CHARS = set('<>;"\\`{}|')


class Validator:
    @staticmethod
    def _clean(value) -> str:
        if value is None:
            return ""
        return str(value).strip()

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = self._clean(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if any(ord(ch) < 32 or ch in FORBIDDEN_TEXT_CHARS for ch in text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not re.fullmatch(r"[A-Za-z0-9]{1,20}", text):
            return False, "Student ID may only contain letters and digits (1-20 characters)."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, err
        text = self._clean(value)
        if not all(ch.isalpha() or ch in " .-'" for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain whitespace."
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not re.fullmatch(r"[0-9A-Za-z+\-()@. _]+", text):
            return False, "Contact information may only contain digits, letters and + - ( ) @ . _"
        return True, ""

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not re.fullmatch(r"[A-Za-z0-9\-]{1,30}", self._clean(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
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
        text = self._clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d{1,9}", text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
