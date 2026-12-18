"""Input validation. Every validator returns a tuple (bool valid, str error)."""
import re
from datetime import date, datetime

ILLEGAL_CHARS_PATTERN = re.compile(r"""[\x00-\x1f\x7f<>;'"\\`]""")


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    return "" if value is None else str(value).strip()


class Validator:
    """Input validation rules from the PRD."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]{1,20}")
    NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]{0,19}")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]{1,30}")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    PHONE_PATTERN = re.compile(r"\+?\d[\d\- ]{4,28}\d")
    EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")

    def _check_text(self, value, label, min_len, max_len, optional=False):
        text = clean_text(value)
        if not text:
            return (True, "") if optional else (False, f"{label} cannot be empty.")
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if ILLEGAL_CHARS_PATTERN.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_PATTERN.fullmatch(text):
            return False, ("Name must be 1-20 characters using Chinese or English letters, "
                           "spaces, dots or hyphens.")
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        length = len(str(value))
        if length < 6:
            return False, "Password must be at least 6 characters."
        if length > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.PHONE_PATTERN.fullmatch(text) or self.EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (1-30 characters)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, optional=True)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, optional=True)

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date string or a date object."""
        if isinstance(value, date):
            return True, ""
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date (YYYY-MM-DD)."
        return True, ""

    def validate_stock_quantity(self, value):
        text = clean_text(value)
        try:
            number = int(text)
        except (TypeError, ValueError):
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 100000:
            return False, "Stock quantity is too large (maximum 100000)."
        return True, ""

    def validate_role(self, value):
        if clean_text(value) in ("0", "1"):
            return True, ""
        return False, "Enter 0 (regular user) or 1 (administrator)."


validator = Validator()
