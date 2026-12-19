"""Input validation rules for users, books, dates and circulation data."""
import datetime
import re

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z \.\-\u00b7]*")
    TEL_RE = re.compile(r"(\+?\d[\d\- ]{4,28}\d|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_RE = re.compile(r"\d+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots and hyphens."
        return True, ""

    def validate_password(self, value):
        """Password strength: non-empty, length limits, and recommended letters plus digits."""
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too weak: it must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        if self.CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        if not (re.search(r"[A-Za-z]", raw) and re.search(r"\d", raw)):
            return False, "Password is too weak: it should contain both letters and digits."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date is required (format YYYY-MM-DD)."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_text(self, value, field, max_length, required=True):
        text = self._text(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) > max_length:
            return False, f"{field} must be at most {max_length} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_non_negative_int(self, value, field="Stock quantity"):
        text = self._text(value)
        if not self.INT_RE.fullmatch(text):
            return False, f"{field} must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, f"{field} is too large."
        return True, ""

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 30, True)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20, True)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, False)

    def validate_stock(self, value):
        return self.validate_non_negative_int(value, "Stock quantity")

    def validate_search_keyword(self, value):
        return self.validate_text(value, "Search keyword", 30, False)


validator = Validator()
