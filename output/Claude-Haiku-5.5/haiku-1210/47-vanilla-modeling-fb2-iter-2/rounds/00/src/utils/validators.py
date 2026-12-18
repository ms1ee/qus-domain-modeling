"""Input validation rules for user, book and circulation data."""
import re
from datetime import datetime

CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]*")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
QUANTITY_RE = re.compile(r"[0-9]+")
MAX_QUANTITY = 100000


class Validator:
    """Each validate_* method returns (is_valid: bool, error_message: str)."""

    def _text(self, value, label, max_len):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._text(value, "Student ID", 20)
        if not ok:
            return ok, msg
        if not STUDENT_ID_RE.fullmatch(str(value).strip()):
            return False, "Student ID may contain only letters and digits (1-20 characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password must be at most 32 characters."
        if CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._text(value, "Name", 20)
        if not ok:
            return ok, msg
        if not NAME_RE.fullmatch(str(value).strip()):
            return False, "Name may contain only Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if PHONE_RE.fullmatch(text) or EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        ok, msg = self._text(value, "Book ID", 30)
        if not ok:
            return ok, msg
        if not BOOK_ID_RE.fullmatch(str(value).strip()):
            return False, "Book ID may contain only letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 30)

    def validate_author(self, value):
        return self._text(value, "Author", 20)

    def validate_category(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self._text(text, "Category", 10)

    def validate_publisher(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self._text(text, "Publisher", 30)

    def validate_search_text(self, value):
        return self._text(value, "Search keyword", 30)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_quantity(self, value):
        if isinstance(value, bool):
            return False, "Quantity must be a non-negative integer."
        text = "" if value is None else str(value).strip()
        if not QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > MAX_QUANTITY:
            return False, f"Quantity must not exceed {MAX_QUANTITY}."
        return True, ""


validator = Validator()
