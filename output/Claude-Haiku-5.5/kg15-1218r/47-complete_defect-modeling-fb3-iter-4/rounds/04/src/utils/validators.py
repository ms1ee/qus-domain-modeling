"""Input validation rules for students, books, dates and free text."""

import re
from datetime import datetime


class Validator:
    """Each validate_* method returns (bool valid, str error_message)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    TEL_RE = re.compile(r"^(\+?[0-9][0-9 \-()]*|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_RE = re.compile(r"^\d+$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    FORBIDDEN_RE = re.compile(r"[<>;`]")
    LETTER_RE = re.compile(r"[A-Za-z]")
    DIGIT_RE = re.compile(r"[0-9]")
    MIN_PASSWORD_LENGTH = 6
    MAX_PASSWORD_LENGTH = 32
    MAX_STOCK = 1000000

    def _text(self, value):
        return "" if value is None else str(value).strip()

    def _free_text(self, value, label, max_len):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self.CONTROL_RE.search(text) or self.FORBIDDEN_RE.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def _optional_text(self, value, label, max_len):
        if self._text(value) == "":
            return True, ""
        return self._free_text(value, label, max_len)

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {self.MIN_PASSWORD_LENGTH} characters."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if self.CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if not (self.LETTER_RE.search(text) and self.DIGIT_RE.search(text)):
            return False, "Password should contain both letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese or English letters, spaces, periods, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.TEL_RE.match(text):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_date(self, value):
        text = self._text(value)
        if not self.DATE_RE.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN style)."
        return True, ""

    def validate_book_name(self, value):
        return self._free_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._free_text(value, "Author", 20)

    def validate_category(self, value):
        return self._optional_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._optional_text(value, "Publisher", 30)

    def validate_stock(self, value):
        text = self._text(value)
        if not self.STOCK_RE.match(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > self.MAX_STOCK:
            return False, f"Stock quantity must not exceed {self.MAX_STOCK}."
        return True, ""


validator = Validator()
