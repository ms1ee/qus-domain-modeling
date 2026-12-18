"""Input validation rules for user, book and circulation data."""
import datetime
import re

from config import settings

_NAME_PATTERN = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
_ALNUM_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
_BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ]{4,28}$")
_EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
_WHITESPACE_PATTERN = re.compile(r"\s")


class Validator:
    """Every validate_* method returns (bool valid, str error_message)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, min_len, max_len, allow_empty=False):
        text = self._text(value)
        if not text:
            return (True, "") if allow_empty else (False, f"{label} cannot be empty.")
        if _CONTROL_PATTERN.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: non-empty, configured length range, letters and digits only."""
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < settings.STUDENT_ID_MIN_LENGTH or len(text) > settings.STUDENT_ID_MAX_LENGTH:
            return False, (
                f"Student ID must be {settings.STUDENT_ID_MIN_LENGTH}-"
                f"{settings.STUDENT_ID_MAX_LENGTH} characters long."
            )
        if not _ALNUM_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password: non-empty, no whitespace, within the configured length range."""
        if value is None or value == "":
            return False, "Password cannot be empty."
        text = str(value)
        if _WHITESPACE_PATTERN.search(text):
            return False, "Password cannot contain spaces."
        if _CONTROL_PATTERN.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < settings.MIN_PASSWORD_LENGTH or len(text) > settings.MAX_PASSWORD_LENGTH:
            return False, (
                f"Password must be {settings.MIN_PASSWORD_LENGTH}-"
                f"{settings.MAX_PASSWORD_LENGTH} characters long (letters and digits recommended)."
            )
        return True, ""

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese or English letters with basic punctuation."""
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be at most 20 characters long."
        if not _NAME_PATTERN.match(text):
            return False, (
                "Name may only contain letters, Chinese characters, spaces, dots, "
                "apostrophes and hyphens, and must start with a letter or Chinese character."
            )
        return True, ""

    def validate_tel(self, value):
        """Contact: optional; a phone number or an email address (max 30 characters)."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters long."
        if "@" in text:
            if _EMAIL_PATTERN.match(text):
                return True, ""
            return False, "Invalid email address format."
        if _PHONE_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        """Date: YYYY-MM-DD and a real calendar date."""
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date (check the day and month)."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits and hyphens (ISBN style)."""
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not _BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        """Category: optional, 1-10 characters."""
        return self._check_text(value, "Category", 1, 10, allow_empty=True)

    def validate_publisher(self, value):
        """Publisher: optional, 1-30 characters."""
        return self._check_text(value, "Publisher", 1, 30, allow_empty=True)

    def validate_non_negative_int(self, value):
        """Quantity: whole number, zero or greater, within the configured maximum."""
        text = self._text(value)
        if not text:
            return False, "Quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Quantity must be a whole number."
        if number < 0:
            return False, "Quantity cannot be negative."
        if number > settings.MAX_STOCK_QUANTITY:
            return False, f"Quantity cannot exceed {settings.MAX_STOCK_QUANTITY}."
        return True, ""


validator = Validator()
