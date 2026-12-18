"""Input validation rules for user-supplied data."""
import datetime
import re


def _text(value):
    return "" if value is None else str(value).strip()


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    TEL_RE = re.compile(r"\+?\d[\d\- ]{4,28}\d")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    QUANTITY_RE = re.compile(r"[0-9]+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    MAX_PASSWORD_LENGTH = 64
    MAX_QUANTITY = 1000000

    def _check_length(self, text, field, min_len, max_len):
        if self.CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = _text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if self.CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        text = _text(value)
        if not text:
            return False, "Name cannot be empty."
        ok, msg = self._check_length(text, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = _text(value)
        if not text:
            return True, ""
        ok, msg = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if self.EMAIL_RE.fullmatch(text) or self.TEL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = _text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID must be 1-30 letters, digits or hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = _text(value)
        if not text:
            return False, "Book title cannot be empty."
        return self._check_length(text, "Book title", 1, 30)

    def validate_author(self, value):
        text = _text(value)
        if not text:
            return False, "Author cannot be empty."
        return self._check_length(text, "Author", 1, 20)

    def validate_category(self, value):
        text = _text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Category", 1, 10)

    def validate_publisher(self, value):
        text = _text(value)
        if not text:
            return True, ""
        return self._check_length(text, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date. Empty values are rejected."""
        text = _text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use the format YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "Invalid date. Check the month and day values."
        return True, ""

    def validate_optional_date(self, value):
        if _text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_quantity(self, value):
        text = _text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > self.MAX_QUANTITY:
            return False, "Quantity is too large."
        return True, ""

    def validate_keyword(self, value):
        text = _text(value)
        if not text:
            return False, "Keyword cannot be empty."
        return self._check_length(text, "Keyword", 1, 50)


validator = Validator()
