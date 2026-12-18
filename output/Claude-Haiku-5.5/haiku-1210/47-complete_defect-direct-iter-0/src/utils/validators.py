"""Input validation rules for user, book and circulation data."""
import re
from datetime import datetime


class Validator:
    """Each validate_* method returns (is_valid: bool, error_message: str)."""

    MAX_INPUT_LENGTH = 255
    _ALNUM_RE = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    _NAME_RE = re.compile(r"[\w .'\-]+")
    _CONTACT_RE = re.compile(r"[\w .@+()\-]+")
    _DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    _DIGITS_RE = re.compile(r"[0-9]{1,9}")
    _CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _norm(value):
        return "" if value is None else str(value).strip()

    def _text(self, value, field, min_len, max_len, required=True):
        raw = "" if value is None else str(value)
        if len(raw) > self.MAX_INPUT_LENGTH:
            return False, f"{field} is too long."
        text = raw.strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be between {min_len} and {max_len} characters."
        if self._CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, message = self._text(value, "Student ID", 1, 20)
        if not ok:
            return ok, message
        if not self._ALNUM_RE.fullmatch(self._norm(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) > 64:
            return False, "Password is too long (maximum 64 characters)."
        if self._CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, message = self._text(value, "Name", 1, 20)
        if not ok:
            return ok, message
        if not self._NAME_RE.fullmatch(self._norm(value)):
            return False, "Name may contain letters (including Chinese), digits, spaces, '.', apostrophes and '-' only."
        return True, ""

    def validate_contact(self, value):
        ok, message = self._text(value, "Contact", 1, 30, required=False)
        if not ok:
            return ok, message
        text = self._norm(value)
        if text and not self._CONTACT_RE.fullmatch(text):
            return False, "Contact may contain letters, digits, spaces and . @ + - ( ) only."
        return True, ""

    def validate_book_id(self, value):
        ok, message = self._text(value, "Book ID", 1, 30)
        if not ok:
            return ok, message
        if not self._BOOK_ID_RE.fullmatch(self._norm(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        text = self._norm(value)
        if not text:
            return False, "Date cannot be empty."
        if not self._DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not self._norm(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, field="Quantity"):
        text = self._norm(value)
        if not self._DIGITS_RE.fullmatch(text):
            return False, f"{field} must be a non-negative whole number."
        return True, ""


validator = Validator()
