"""Input validation rules shared by services and menus. Every method returns (valid, message)."""
import re
from datetime import datetime


class Validator:
    _ID_RE = re.compile(r"[A-Za-z0-9]+")
    _BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_]*")
    _NAME_RE = re.compile(r"\w[\w .'\-]*")
    _TEL_RE = re.compile(r"\+?[0-9][0-9\- ]*|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    _STOCK_RE = re.compile(r"\d{1,7}")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _length(self, value, label, min_len, max_len, required):
        text = self._text(value)
        if not text:
            return (False, f"{label} cannot be empty.") if required else (True, "")
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._length(value, "Student ID", 1, 20, True)
        if not ok:
            return ok, msg
        if not self._ID_RE.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._length(value, "Name", 1, 20, True)
        if not ok:
            return ok, msg
        if not self._NAME_RE.fullmatch(self._text(value)):
            return False, "Name may contain letters (including Chinese), digits, spaces and . ' -"
        return True, ""

    def validate_book_name(self, value):
        return self._length(value, "Book title", 1, 30, True)

    def validate_book_id(self, value):
        ok, msg = self._length(value, "Book ID", 1, 30, True)
        if not ok:
            return ok, msg
        if not self._BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits, '-' and '_'."
        return True, ""

    def validate_author(self, value):
        return self._length(value, "Author", 1, 20, True)

    def validate_category(self, value):
        return self._length(value, "Category", 1, 10, False)

    def validate_publisher(self, value):
        return self._length(value, "Publisher", 1, 30, False)

    def validate_tel(self, value):
        ok, msg = self._length(value, "Contact", 1, 30, False)
        if not ok or not self._text(value):
            return ok, msg
        if not self._TEL_RE.fullmatch(self._text(value)):
            return False, "Contact must be a phone number or an e-mail address."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_publish_time(self, value):
        if not self._text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self._STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
