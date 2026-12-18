"""Input validation rules for users, books, quantities and dates."""
import re
from datetime import datetime

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z]+( [\u4e00-\u9fa5A-Za-z]+)*$")
BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9 -]{4,28}[0-9]$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
QUANTITY_RE = re.compile(r"^\d+$")
MAX_QUANTITY = 1000000

PASSWORD_MIN_LENGTH = 6
# Section 3.2.1 (password column is VARCHAR(32)) limits passwords to 32 characters.
PASSWORD_MAX_LENGTH = 32


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _check_length(text, low, high, label):
        if text == "":
            return False, f"{label} cannot be empty."
        if CONTROL_CHARS_RE.search(text):
            return False, f"{label} contains illegal control characters."
        if not low <= len(text) <= high:
            return False, f"{label} must be {low}-{high} characters long (got {len(text)})."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 20, "Student ID")
        if not ok:
            return False, message
        if not STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if CONTROL_CHARS_RE.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 20, "Name")
        if not ok:
            return False, message
        if not NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, English letters and single spaces."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(self._text(value), 1, 30, "Book title")

    def validate_book_id(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 30, "Book ID")
        if not ok:
            return False, message
        if not BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, hyphens and underscores."
        return True, ""

    def validate_author(self, value):
        return self._check_length(self._text(value), 1, 20, "Author")

    def validate_category(self, value):
        return self._check_length(self._text(value), 1, 10, "Category")

    def validate_publisher(self, value):
        return self._check_length(self._text(value), 1, 30, "Publisher")

    def validate_tel(self, value):
        text = self._text(value)
        ok, message = self._check_length(text, 1, 30, "Contact")
        if not ok:
            return False, message
        if not (PHONE_RE.match(text) or EMAIL_RE.match(text)):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if text == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-05-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_quantity(self, value):
        text = self._text(value)
        if text == "":
            return False, "Quantity cannot be empty."
        if not QUANTITY_RE.match(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > MAX_QUANTITY:
            return False, f"Quantity is too large (maximum {MAX_QUANTITY})."
        return True, ""

    @staticmethod
    def parse_date(text):
        """Return a datetime.date for a valid YYYY-MM-DD string, otherwise None."""
        try:
            return datetime.strptime(str(text).strip(), "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return None


validator = Validator()
