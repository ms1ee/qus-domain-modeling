"""Input validation rules for user, book, date and file inputs."""
import re
from datetime import datetime

from config.settings import DATE_FORMAT

ILLEGAL_TEXT_PATTERN = re.compile(r"[\x00-\x1f\x7f<>{}\[\]\\\"`;$%^*=|~]")
STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
NAME_PATTERN = re.compile(r"^\w[\w .'\-]*$")
BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_]*$")
PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 \-()]{4,28}[0-9]$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DIGITS_PATTERN = re.compile(r"[0-9]+")
HAS_LETTER_PATTERN = re.compile(r"[A-Za-z]")
HAS_DIGIT_PATTERN = re.compile(r"[0-9]")

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 32


class Validator:
    """Collection of validation methods. Each returns (bool valid, str error)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _free_text(text, label, max_len):
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if ILLEGAL_TEXT_PATTERN.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters."
        if not NAME_PATTERN.match(text):
            return False, "Name may only contain letters, digits, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters long."
        if len(raw) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        if not (HAS_LETTER_PATTERN.search(raw) and HAS_DIGIT_PATTERN.search(raw)):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if PHONE_PATTERN.match(text) or EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits, hyphens and underscores."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        return self._free_text(text, "Book title", 30)

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._free_text(text, "Author", 20)

    def validate_category(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        return self._free_text(text, "Category", 10)

    def validate_publisher(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        return self._free_text(text, "Publisher", 30)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date is required in YYYY-MM-DD format."
        if not DATE_PATTERN.match(text):
            return False, "Date must use the YYYY-MM-DD format (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, DATE_FORMAT)
        except ValueError:
            return False, "Date does not exist. Please enter a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if text == "":
            return False, "Stock quantity is required."
        if not DIGITS_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if len(text) > 9:
            return False, "Stock quantity is too large."
        return True, ""

    def validate_search_keyword(self, value):
        text = self._text(value)
        if not text:
            return False, "Keyword cannot be empty."
        return self._free_text(text, "Keyword", 30)

    def validate_file_path(self, value):
        text = self._text(value)
        if not text:
            return False, "File path cannot be empty."
        if len(text) > 260:
            return False, "File path is too long."
        return True, ""


validator = Validator()
