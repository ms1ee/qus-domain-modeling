"""Input validation rules used by the command-line interface and services."""
import re
from datetime import datetime


def clean_text(value):
    """Return the stripped string form of value ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    """Validates values and returns (is_valid, error_message)."""

    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z \u00b7.'\-]*$")
    TEL_PATTERN = re.compile(r"^[A-Za-z0-9+\-@._() ]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-_.]+$")
    DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    STOCK_PATTERN = re.compile(r"^[0-9]+$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    PASSWORD_MIN_LENGTH = 6
    PASSWORD_MAX_LENGTH = 32  # Data Validation rule 3.2.1 (6-32 characters)

    def has_control_characters(self, value):
        """Return True if value contains control characters."""
        return bool(self.CONTROL_PATTERN.search(str(value)))

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < self.PASSWORD_MIN_LENGTH:
            return False, "Password must be at least 6 characters long."
        if len(text) > self.PASSWORD_MAX_LENGTH:
            return False, "Password cannot exceed 32 characters."
        if self.has_control_characters(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.match(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional field
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.TEL_PATTERN.match(text):
            return False, "Contact may only contain letters, digits, + - @ . ( ) and spaces."
        return True, ""

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.' (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self.has_control_characters(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if self.has_control_characters(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        return True, ""

    def validate_publisher(self, value):
        text = clean_text(value)
        if not text:
            return True, ""  # optional
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        return True, ""

    def validate_stock(self, value):
        text = clean_text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is too large (maximum 1000000)."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if clean_text(value) == "":
            return True, ""
        return self.validate_date(value)


validator = Validator()
