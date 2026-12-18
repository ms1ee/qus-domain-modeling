"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from utils.dates import DATE_FORMAT, parse_date

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
SPECIAL_SYMBOLS = ("<", ">")
STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
NAME_RE = re.compile(r"[\w .'\-]+")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
TEL_RE = re.compile(r"\+?[0-9][0-9 \-]{4,28}[0-9]|[^@\s]+@[^@\s]+\.[^@\s]+")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
INT_RE = re.compile(r"\d{1,9}")


class Validator:
    @staticmethod
    def _check_text(value, label, max_len, min_len=1, required=True, pattern=None, pattern_msg=None):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        if CONTROL_CHARS.search(text):
            return False, f"{label} contains invalid control characters."
        if any(symbol in text for symbol in SPECIAL_SYMBOLS):
            return False, f"{label} contains special symbols (< >) that are not allowed."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_msg or f"{label} has an invalid format."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(
            value, "Student ID", 10, min_len=4, pattern=STUDENT_ID_RE,
            pattern_msg="Student ID may only contain letters and digits.")

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must not exceed {PASSWORD_MAX_LENGTH} characters."
        if any(ch.isspace() for ch in text):
            return False, "Password must not contain spaces."
        if CONTROL_CHARS.search(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(
            value, "Name", 20, pattern=NAME_RE,
            pattern_msg="Name may only contain letters, digits, spaces, dots, hyphens and apostrophes.")

    def validate_book_id(self, value):
        return self._check_text(
            value, "Book ID", 30, pattern=BOOK_ID_RE,
            pattern_msg="Book ID may only contain letters, digits and hyphens.")

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_tel(self, value):
        return self._check_text(
            value, "Contact", 30, required=False, pattern=TEL_RE,
            pattern_msg="Contact must be a phone number or an e-mail address.")

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"Date cannot be empty. Use the format {DATE_FORMAT.replace('%Y', 'YYYY').replace('%m', 'MM').replace('%d', 'DD')}."
        if not DATE_RE.fullmatch(text) or parse_date(text) is None:
            return False, f"Invalid date '{text}'. Use the format YYYY-MM-DD with a real calendar date."
        return True, ""

    def validate_non_negative_int(self, value, label="Value"):
        text = "" if value is None else str(value).strip()
        if not INT_RE.fullmatch(text):
            return False, f"{label} must be a non-negative whole number."
        return True, ""


validator = Validator()
