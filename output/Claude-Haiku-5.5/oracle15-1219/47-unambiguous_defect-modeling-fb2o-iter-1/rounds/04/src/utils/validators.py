"""Input validation rules for user, book and circulation data."""
import re
from datetime import date, datetime

FORBIDDEN_CHARACTERS = set("<>;'\"\\`*%&|$")
STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ]{4,28}$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
# YYYY-MM-DD (or YYYY/MM/DD), month and day may be one or two digits,
# optionally followed by a time component such as " 10:30" or "T10:30:00".
DATE_PATTERN = re.compile(
    r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?$"
)
INT_PATTERN = re.compile(r"^\d+$")


class Validator:
    def _text(self, value, field, min_len, max_len):
        if value is None or not isinstance(value, str):
            return False, f"{field} cannot be empty."
        text = value.strip()
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, (
                f"{field} must be between {min_len} and {max_len} characters "
                f"(got {len(text)})."
            )
        if any(ord(ch) < 32 or ch in FORBIDDEN_CHARACTERS for ch in text):
            return False, f"{field} contains illegal characters or symbols."
        return True, ""

    def _optional_text(self, value, field, min_len, max_len):
        if value is None or not str(value).strip():
            return True, ""
        return self._text(str(value), field, min_len, max_len)

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID is too short (4-10 characters)."
        if len(text) > 10:
            return False, "Student ID is too long (4-10 characters)."
        if not STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        return self._text(value, "Name", 1, 20)

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if not isinstance(value, str):
            return False, "Password must be text."
        if len(value) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(value) > 32:
            return False, "Password is too long (maximum 32 characters)."
        if any(ch.isspace() for ch in value):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or email, up to 30 characters."""
        if value is None or not str(value).strip():
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact is too long (maximum 30 characters)."
        if PHONE_PATTERN.match(text) or EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._optional_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._optional_text(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Validate an optional date.

        An empty value means no date was given and is valid (publication time is optional).
        Otherwise the date must use a standard form, be a real calendar date, and not be
        in the future. date/datetime objects are accepted directly.
        """
        today = date.today()
        if value is None:
            return True, ""
        if isinstance(value, datetime):
            value = value.date()
        if isinstance(value, date):
            if value > today:
                return False, "The date cannot be in the future."
            return True, ""
        text = str(value).strip()
        if not text:
            return True, ""
        match = DATE_PATTERN.match(text)
        if not match:
            return False, "Invalid date format. Use YYYY-MM-DD, e.g. 2024-05-31."
        year, month, day = (int(part) for part in match.groups())
        try:
            parsed = date(year, month, day)
        except ValueError:
            return False, "The date does not exist in the calendar."
        if year < 1000:
            return False, "The year is out of the supported range."
        if parsed > today:
            return False, "The date cannot be in the future."
        return True, ""

    def validate_non_negative_int(self, value):
        text = "" if value is None else str(value).strip()
        if not INT_PATTERN.match(text):
            return False, "Must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "The number is too large (maximum 1000000)."
        return True, ""


validator = Validator()
