"""Input validation rules for user and book data and for menu input."""
import re
from datetime import datetime

FORBIDDEN_CHARS_RE = re.compile(r"[<>\"`;\\/\x00-\x1f]")


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]{1,20}$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]{1,30}$")
    TEL_RE = re.compile(r"^\+?[0-9A-Za-z\-\s@._()]{1,30}$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    INT_RE = re.compile(r"^\d{1,9}$")
    MIN_PASSWORD_LENGTH = 8
    MAX_PASSWORD_LENGTH = 32

    def _text_field(self, value, field, min_len, max_len):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if FORBIDDEN_CHARS_RE.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if not text.strip():
            return False, "Password cannot be blank."
        if any(ch.isspace() for ch in text) or FORBIDDEN_CHARS_RE.search(text):
            return False, "Password cannot contain spaces or illegal characters."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {self.MIN_PASSWORD_LENGTH} characters long."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if not (re.search(r"[A-Za-z]", text) and re.search(r"[0-9]", text)):
            return False, "Password must contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        return self._text_field(value, "Name", 1, 20)

    def validate_tel(self, value, optional=False):
        text = "" if value is None else str(value).strip()
        if not text:
            if optional:
                return True, ""
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_RE.match(text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID must be 1-30 letters, digits or hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._text_field(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text_field(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text_field(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._text_field(value, "Publisher", 1, 30)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not self.DATE_RE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value, field="Stock quantity"):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{field} cannot be empty."
        if not self.INT_RE.match(text):
            return False, f"{field} must be a non-negative integer."
        return True, ""

    def validate_role(self, value):
        text = "" if value is None else str(value).strip()
        if text not in ("0", "1"):
            return False, "Role must be 0 (regular user) or 1 (administrator)."
        return True, ""

    def validate_file_path(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "File path cannot be empty."
        if "\x00" in text:
            return False, "File path contains illegal characters."
        return True, ""


validator = Validator()
