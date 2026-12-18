"""Input validation rules for user and book data."""
import re
from datetime import datetime, date

from config.settings import MIN_PASSWORD_LENGTH, MAX_PASSWORD_LENGTH

FORBIDDEN_CHARS = re.compile(r"[\x00-\x1f\x7f<>\"\\;`]")
NAME_PATTERN = re.compile(r"[A-Za-z\u4e00-\u9fff .'\-]+")
CONTACT_PATTERN = re.compile(r"[0-9A-Za-z+\-() @.]+")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-_]+")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")


class Validator:
    """Validates student, book and date input. Every method returns (bool valid, str error)."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, field, min_len, max_len, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if FORBIDDEN_CHARS.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4 or len(text) > 20:
            return False, "Student ID must be 4-20 characters long."
        if not STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < MIN_PASSWORD_LENGTH or len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be {MIN_PASSWORD_LENGTH}-{MAX_PASSWORD_LENGTH} characters long."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if FORBIDDEN_CHARS.search(text):
            return False, "Password contains illegal characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not NAME_PATTERN.fullmatch(self._clean(value)):
            return False, "Name may only contain letters, Chinese characters, spaces, '.', '-' and apostrophes."
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters long."
        if not CONTACT_PATTERN.fullmatch(text):
            return False, "Contact may only contain digits, letters and + - ( ) @ . or spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits, '-' and '_'."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        if isinstance(value, date):
            return True, ""
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_PATTERN.fullmatch(text):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = self._clean(value)
        if not re.fullmatch(r"\d+", text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Stock quantity is unreasonably large (max 100000)."
        return True, ""


validator = Validator()
