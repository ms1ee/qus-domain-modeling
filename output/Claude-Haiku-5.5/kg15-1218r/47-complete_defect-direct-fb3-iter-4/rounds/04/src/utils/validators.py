"""Input validation for user-entered data (formats, lengths, business value rules)."""
import re
from datetime import date, datetime

from config.settings import DATE_FORMAT

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-\u00b7]*")
_PHONE_RE = re.compile(r"\+?\d[\d \-]{4,28}\d")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_STOCK_RE = re.compile(r"[0-9]+")
_HAS_LETTER_RE = re.compile(r"[A-Za-z]")
_HAS_DIGIT_RE = re.compile(r"[0-9]")
_HAS_SPECIAL_RE = re.compile(r"[^A-Za-z0-9]")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 64


class Validator:
    @staticmethod
    def _text(value):
        if value is None or not isinstance(value, str):
            return None
        return value.strip()

    @staticmethod
    def _check_length(value, label, min_len, max_len):
        if value is None:
            return False, f"{label} must be a text value."
        if value == "":
            return False, f"{label} cannot be empty."
        if len(value) < min_len or len(value) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if _CONTROL_RE.search(value):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, "Student ID", 1, 20)
        if not ok:
            return ok, message
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters or spaces)."
        return True, ""

    def validate_password(self, value):
        if value is None or not isinstance(value, str) or value.strip() == "":
            return False, "Password cannot be empty."
        if len(value) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters long."
        if _CONTROL_RE.search(value):
            return False, "Password contains illegal control characters."
        if len(value) < MIN_PASSWORD_LENGTH:
            return False, (f"Password is too weak. It must be at least {MIN_PASSWORD_LENGTH} "
                           "characters long and include letters, digits and a special character.")
        if not (_HAS_LETTER_RE.search(value) and _HAS_DIGIT_RE.search(value)
                and _HAS_SPECIAL_RE.search(value)):
            return False, ("Password is too weak. It must include letters, digits and at least "
                           "one special character.")
        return True, ""

    def validate_date(self, value):
        if isinstance(value, (date, datetime)):
            value = value.strftime(DATE_FORMAT)
        elif value is None:
            value = ""
        elif not isinstance(value, str):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        text = value.strip()
        if not text:
            return False, "Date cannot be empty. Please use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "The date does not exist. Please check the day and month (format YYYY-MM-DD)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, "Name", 1, 20)
        if not ok:
            return ok, message
        if not _NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, message
        if _PHONE_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, "Book ID", 1, 30)
        if not ok:
            return ok, message
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        return self._check_length(text, "Book title", 1, 30)

    def validate_author(self, value):
        text = self._text(value)
        return self._check_length(text, "Author", 1, 20)

    def validate_category(self, value):
        text = self._text(value)
        return self._check_length(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = self._text(value)
        return self._check_length(text, "Publisher", 1, 30)

    def validate_publish_time(self, value):
        """Publication time is optional; when provided it must be a valid YYYY-MM-DD date."""
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative whole number."
        if isinstance(value, int):
            text = str(value)
        elif isinstance(value, str):
            text = value.strip()
        else:
            return False, "Stock quantity must be a non-negative whole number."
        if not _STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Stock quantity is too large (maximum 1000000)."
        return True, ""


validator = Validator()
