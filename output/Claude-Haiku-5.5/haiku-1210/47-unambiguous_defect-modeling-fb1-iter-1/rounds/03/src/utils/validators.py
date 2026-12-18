"""Input validation rules for user and book data."""
import re
from datetime import datetime

FORBIDDEN_CHARS = frozenset('<>;"`\\')


def clean_text(value):
    """Convert any value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


class Validator:
    @staticmethod
    def _check_text(value, label, min_len, max_len):
        text = clean_text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        for ch in text:
            if ch in FORBIDDEN_CHARS or not ch.isprintable():
                return False, f"{label} contains an illegal character: {ch!r}."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4 or len(text) > 10:
            return False, "Student ID must be 4-10 characters long."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(text) > 20:
            return False, "Password is too long (maximum 20 characters)."
        if text != text.strip():
            return False, "Password cannot start or end with spaces."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20)

    def validate_contact(self, value):
        text = clean_text(value)
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact must be at most 30 characters long."
        if not re.fullmatch(r"[\w@.+\-() ]+", text):
            return False, "Contact must be a phone number or an email address."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", text):
            return False, "Book ID may contain only letters, digits, hyphens and underscores (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30)

    def validate_quantity(self, value):
        text = clean_text(value)
        if text == "":
            return False, "Quantity cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Quantity is too large (maximum 1000000)."
        return True, ""


validator = Validator()
