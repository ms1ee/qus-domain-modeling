"""Input validation for student IDs, passwords, names, book fields and dates."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT


def first_error(results):
    """Given a list of (bool, message) tuples, return the first error message or None."""
    for ok, msg in results:
        if not ok:
            return msg
    return None


class Validator:
    PASSWORD_MIN = 6
    PASSWORD_MAX = 32

    _STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID = re.compile(r"[A-Za-z0-9\-]+")
    _NAME = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .]*")
    _TEL = re.compile(r"[0-9+\-() ]+")
    _EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _INT = re.compile(r"\d+")

    def _clean(self, value):
        return "" if value is None else str(value).strip()

    def validate_length(self, value, label, min_len, max_len):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self.validate_length(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self._STUDENT_ID.fullmatch(self._clean(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters long."
        if len(text) > self.PASSWORD_MAX:
            return False, f"Password must not exceed {self.PASSWORD_MAX} characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self.validate_length(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self._NAME.fullmatch(self._clean(value)):
            return False, "Name may only contain Chinese or English letters, spaces and dots."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self.validate_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self._BOOK_ID.fullmatch(self._clean(value)):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self.validate_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self.validate_length(value, "Author", 1, 20)

    def validate_optional_text(self, value, label, max_len):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if self._TEL.fullmatch(text) or self._EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not self._DATE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Quantity"):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if not self._INT.fullmatch(text):
            return False, f"{label} must be a non-negative whole number."
        return True, ""


validator = Validator()
