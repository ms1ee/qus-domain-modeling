"""Input validation rules for users, books and circulation data."""
import re
from datetime import datetime


def first_error(*results: tuple[bool, str]) -> str:
    """Return the first error message from a sequence of (ok, error) results, or ''."""
    for ok, error in results:
        if not ok:
            return error
    return ""


class Validator:
    _STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    _PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}[0-9]")
    _EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _STOCK_RE = re.compile(r"[0-9]+")
    _NAME_PUNCT = " .-'"

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_control_chars(text: str) -> bool:
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def validate_student_id(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Student ID cannot be empty."
        if len(s) < 4 or len(s) > 10:
            return False, "Student ID must be 4-10 characters long."
        if not self._STUDENT_ID_RE.fullmatch(s):
            return False, "Student ID may contain only letters and digits."
        return True, ""

    def validate_name(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Name cannot be empty."
        if len(s) > 20:
            return False, "Name must be at most 20 characters long."
        if not all(ch.isalpha() or ch in self._NAME_PUNCT for ch in s):
            return False, "Name may contain only letters (Chinese or English), spaces, '.', '-' and apostrophes."
        return True, ""

    def validate_password(self, value) -> tuple[bool, str]:
        raw = "" if value is None else str(value)
        if raw == "":
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in raw):
            return False, "Password must not contain spaces."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 32:
            return False, "Password must be at most 32 characters long."
        return True, ""

    def validate_tel(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return True, ""  # optional
        if len(s) > 30:
            return False, "Contact must be at most 30 characters long."
        if "@" in s:
            if self._EMAIL_RE.fullmatch(s):
                return True, ""
            return False, "Invalid email address format."
        if self._PHONE_RE.fullmatch(s):
            return True, ""
        return False, "Invalid phone number format (digits, spaces, '-', '(', ')' and optional leading '+')."

    def validate_book_id(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Book ID cannot be empty."
        if len(s) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not self._BOOK_ID_RE.fullmatch(s):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Book title cannot be empty."
        if len(s) > 30:
            return False, "Book title must be at most 30 characters long."
        if self._has_control_chars(s):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Author cannot be empty."
        if len(s) > 20:
            return False, "Author must be at most 20 characters long."
        if self._has_control_chars(s):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return True, ""  # optional
        if len(s) > 10:
            return False, "Category must be at most 10 characters long."
        return True, ""

    def validate_publisher(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return True, ""  # optional
        if len(s) > 30:
            return False, "Publisher must be at most 30 characters long."
        return True, ""

    def validate_date(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Date cannot be empty."
        if not self._DATE_RE.fullmatch(s):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.strptime(s, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value) -> tuple[bool, str]:
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value) -> tuple[bool, str]:
        s = self._text(value)
        if not s:
            return False, "Stock quantity cannot be empty."
        if not self._STOCK_RE.fullmatch(s):
            return False, "Stock quantity must be a non-negative integer."
        if int(s) > 100000:
            return False, "Stock quantity is too large (maximum 100000)."
        return True, ""


validator = Validator()
