"""Input validation rules for the library system."""
import re
from datetime import date, datetime

from config.settings import (PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH,
                             STUDENT_ID_MAX_LENGTH, STUDENT_ID_MIN_LENGTH)

DATE_MIN_YEAR = 1900


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    QUANTITY_PATTERN = re.compile(r"\d{1,6}")
    CONTACT_PATTERN = re.compile(
        r"\+?[0-9][0-9\- ]{4,28}[0-9]|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
    )
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, min_len, max_len):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self.CONTROL_PATTERN.search(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_text(value, "Student ID", STUDENT_ID_MIN_LENGTH, STUDENT_ID_MAX_LENGTH)
        if not ok:
            return ok, msg
        if not self.STUDENT_ID_PATTERN.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if not any(ch.isupper() for ch in text):
            return False, "Password must contain at least one uppercase letter."
        if not any(ch.islower() for ch in text):
            return False, "Password must contain at least one lowercase letter."
        if not any(ch.isdigit() for ch in text):
            return False, "Password must contain at least one digit."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_PATTERN.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_category(self, value):
        """Optional field: empty is valid."""
        if not self._text(value):
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Optional field: empty is valid."""
        if not self._text(value):
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_contact(self, value):
        """Optional field: empty is valid; otherwise phone or e-mail."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if not self.CONTACT_PATTERN.fullmatch(text):
            return False, "Contact must be a valid phone number or e-mail address."
        return True, ""

    def validate_date(self, value):
        """Strict format YYYY-MM-DD; calendar-valid, not in the future, and not before DATE_MIN_YEAR."""
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            parsed = datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            return False, "The date does not exist. Please check the day and month."
        if parsed.year < DATE_MIN_YEAR:
            return False, f"Year must be {DATE_MIN_YEAR} or later."
        if parsed > date.today():
            return False, "Date cannot be in the future."
        return True, ""

    def validate_quantity(self, value):
        text = self._text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.QUANTITY_PATTERN.fullmatch(text):
            return False, "Quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""


validator = Validator()
