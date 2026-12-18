"""Input validation helpers used by the UI and the service layer."""
import datetime as dt
import re


def clean(value) -> str:
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
_BOOK_ID_RE = re.compile(r"^[A-Za-z0-9._\-]+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TEL_RE = re.compile(r"^[0-9A-Za-z@.+\-() ]+$")
_STOCK_RE = re.compile(r"^\d+$")
_NAME_SYMBOLS = " .-'"


class Validator:
    def _check_length(self, text, label, max_len, required=True):
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if _CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.match(text):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_name(self, value):
        text = clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        for ch in text:
            if not (ch.isalpha() or ch in _NAME_SYMBOLS):
                return False, ("Name may contain only letters (Chinese or English), "
                               "spaces, dots, apostrophes or hyphens.")
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        if any(ch.isspace() for ch in text) or _CONTROL_RE.search(text):
            return False, "Password cannot contain spaces or control characters."
        return True, ""

    def validate_date(self, value):
        text = clean(value)
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not _DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            dt.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_tel(self, value):
        text = clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not _TEL_RE.match(text):
            return False, "Contact may contain only digits, letters, spaces and . @ + - ( )."
        return True, ""

    def validate_book_id(self, value):
        text = clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.match(text):
            return False, "Book ID may contain only letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(clean(value), "Book title", 30, True)

    def validate_author(self, value):
        return self._check_length(clean(value), "Author", 20, True)

    def validate_category(self, value):
        return self._check_length(clean(value), "Category", 10, False)

    def validate_publisher(self, value):
        return self._check_length(clean(value), "Publisher", 30, False)

    def validate_publish_time(self, value):
        text = clean(value)
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_non_negative_int(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        text = clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not _STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""

    def validate_text(self, value, label, max_len, required=True):
        return self._check_length(clean(value), label, max_len, required)


validator = Validator()
