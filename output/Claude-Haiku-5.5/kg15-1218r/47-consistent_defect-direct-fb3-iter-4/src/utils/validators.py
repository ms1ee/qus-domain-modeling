"""Input validation helpers used by the UI and the service layer."""
import re
from datetime import date, datetime


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_RE = re.compile(r"[0-9]+")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{0,28}")
    NAME_EXTRA_CHARS = " .'-"

    @staticmethod
    def _clean(value):
        if value is None:
            return ""
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return str(value).strip()

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def _check_text(self, value, label, min_len, max_len, allow_empty=False):
        text = self._clean(value)
        if not text:
            if allow_empty:
                return True, ""
            return False, f"{label} cannot be empty."
        if self._has_control_chars(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} cannot be less than {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, error = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return False, error
        if not self.STUDENT_ID_RE.fullmatch(self._clean(value)):
            return False, "Student ID cannot contain special characters; use letters and digits only."
        return True, ""

    def validate_password(self, value):
        if value is None:
            return False, "Password cannot be empty (password must be 6-40 characters)."
        if not isinstance(value, str):
            return False, "Password must be text (password must be 6-40 characters)."
        if not value or not value.strip():
            return False, "Password cannot be empty (password must be 6-40 characters)."
        if self._has_control_chars(value):
            return False, "Password contains illegal characters (control characters are not allowed)."
        if len(value) < 6:
            return False, "Password cannot be less than 6 characters (password must be 6-40 characters)."
        if len(value) > 40:
            return False, "Password cannot exceed 40 characters (password must be 6-40 characters)."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 1, 20)
        if not ok:
            return False, error
        text = self._clean(value)
        if not all(ch.isalpha() or ch in self.NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, '.', '-' or apostrophes."
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        ok, error = self._check_text(text, "Contact", 1, 30)
        if not ok:
            return False, error
        if self.EMAIL_RE.fullmatch(text) or self.PHONE_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        ok, error = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return False, error
        if not self.BOOK_ID_RE.fullmatch(self._clean(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, allow_empty=True)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, allow_empty=True)

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Date format must be YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Date format must be YYYY-MM-DD (e.g. 2024-03-15)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: the date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def parse_int(self, value):
        """Return value as a non-negative int, or None if it is not one."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        text = self._clean(value)
        if self.INT_RE.fullmatch(text):
            return int(text)
        return None

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        if isinstance(value, int):
            number = value
        else:
            number = self.parse_int(value)
            if number is None:
                return False, "Stock quantity must be a non-negative integer."
        if number < 0 or number > 1000000:
            return False, "Stock quantity must be between 0 and 1000000."
        return True, ""


validator = Validator()
