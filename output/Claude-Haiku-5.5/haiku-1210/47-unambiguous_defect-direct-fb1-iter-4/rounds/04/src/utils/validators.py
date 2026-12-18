"""Input validation rules for user, book, date and quantity data."""

import datetime
import re


class Validator:
    """Validates user input and returns ``(bool valid, str error)`` tuples."""

    STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    PHONE_PATTERN = re.compile(r"\+?[0-9][0-9 \-()]{1,28}[0-9]")
    EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    DIGITS_PATTERN = re.compile(r"\d+")
    NAME_EXTRA_CHARS = " .'-"
    MAX_STOCK = 100000

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def _check_length(self, value, label, min_len, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if not all(ch.isprintable() for ch in text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4 or len(text) > 20:
            return False, "Student ID must be 4-20 characters long."
        if self.STUDENT_ID_PATTERN.fullmatch(text) is None:
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        ok, message = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, message
        text = self._text(value)
        if not all(ch.isalpha() or ch in self.NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        password = str(value)
        if any(ch.isspace() for ch in password):
            return False, "Password cannot contain spaces."
        if len(password) < 6:
            return False, "Password must be at least 6 characters long."
        if len(password) > 32:
            return False, "Password must not exceed 32 characters."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: a phone number or an e-mail address."""
        text = self._text(value)
        if not text:
            return True, ""
        ok, message = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, message
        if self.PHONE_PATTERN.fullmatch(text) or self.EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        """Book ID: 1-30 printable characters without whitespace (ISBN recommended)."""
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if any(ch.isspace() or not ch.isprintable() for ch in text):
            return False, "Book ID cannot contain spaces or control characters."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_length(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_length(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        """Validate a required date in the standard YYYY-MM-DD format."""
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if self.DATE_PATTERN.fullmatch(text) is None:
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-05-31)."
        try:
            parsed = datetime.datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            return False, "This date does not exist in the calendar."
        if parsed.year < 1000:
            return False, "Year must be a four-digit year."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Quantity"):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if self.DIGITS_PATTERN.fullmatch(text) is None:
            return False, f"{label} must be a non-negative whole number."
        if int(text) > self.MAX_STOCK:
            return False, f"{label} must not exceed {self.MAX_STOCK}."
        return True, ""

    def to_int(self, value):
        """Convert a validated non-negative integer string to int, or None."""
        text = self._text(value)
        if self.DIGITS_PATTERN.fullmatch(text) is None:
            return None
        return int(text)


validator = Validator()
