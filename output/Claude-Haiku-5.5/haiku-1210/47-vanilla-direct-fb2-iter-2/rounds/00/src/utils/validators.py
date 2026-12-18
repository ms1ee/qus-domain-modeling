"""Input validation rules shared by the services and the command-line interface."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z .'\-\u00b7]+")
_PHONE_RE = re.compile(r"\+?[0-9][0-9\-() ]*")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUANTITY_RE = re.compile(r"\d{1,9}")


class Validator:
    """Validation rules. Every method returns (bool valid, str error_message)."""

    @staticmethod
    def _text(value, field, max_len):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if _CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def _optional_text(self, value, field, max_len):
        if value is None or str(value).strip() == "":
            return True, ""
        return self._text(value, field, max_len)

    def validate_student_id(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, message = self._text(value, "Name", 20)
        if not ok:
            return ok, message
        if not _NAME_RE.fullmatch(str(value)):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Contact information is optional; when given it must be a phone number or email."""
        if value is None or str(value).strip() == "":
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not _DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_publish_time(self, value):
        if value is None or str(value).strip() == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        ok, message = self._text(value, "Book ID", 30)
        if not ok:
            return ok, message
        if not _BOOK_ID_RE.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 30)

    def validate_author(self, value):
        return self._text(value, "Author", 20)

    def validate_category(self, value):
        return self._optional_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._optional_text(value, "Publisher", 30)

    def validate_quantity(self, value):
        text = "" if value is None else str(value).strip()
        if not _QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number (up to 9 digits)."
        return True, ""


validator = Validator()
