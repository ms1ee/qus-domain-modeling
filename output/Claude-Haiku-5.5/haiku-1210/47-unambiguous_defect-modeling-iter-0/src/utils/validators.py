"""Input validation rules shared by the command-line interface and services."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    WHITESPACE_RE = re.compile(r"\s")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID must be at least 4 characters long."
        if len(text) > 15:
            return False, "Student ID cannot be longer than 15 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters long."
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 20:
            return False, "Password cannot be longer than 20 characters."
        if self.WHITESPACE_RE.search(text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_contact(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot be longer than 30 characters."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number (digits, optionally with +, - or spaces) or an email address."

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-05-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters long."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be 1-30 characters long."
        if self.CONTROL_RE.search(text):
            return False, "Book title contains control characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be 1-20 characters long."
        if self.CONTROL_RE.search(text):
            return False, "Author contains control characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 10:
            return False, "Category must be 1-10 characters long."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Publisher must be 1-30 characters long."
        return True, ""

    def validate_stock(self, value):
        text = self._text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 100000:
            return False, "Stock quantity is unreasonably large (maximum 100000)."
        return True, ""


validator = Validator()
