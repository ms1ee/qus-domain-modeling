"""Input validation rules for user, book and circulation data."""
import datetime
import re


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]*$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ()]{4,28}[0-9]$")
    EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    DIGITS_RE = re.compile(r"^[0-9]+$")
    STOCK_MAX = 1_000_000
    PASSWORD_MIN = 6
    PASSWORD_MAX = 32

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters long."
        if len(text) > self.PASSWORD_MAX:
            return False, f"Password cannot exceed {self.PASSWORD_MAX} characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_title(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author name cannot exceed 20 characters."
        return True, ""

    def validate_category(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = clean_text(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.DIGITS_RE.match(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > self.STOCK_MAX:
            return False, f"Stock quantity cannot exceed {self.STOCK_MAX}."
        return True, ""


validator = Validator()
