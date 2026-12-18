"""Input validation rules shared by the services and the command-line interface."""

import datetime
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID = re.compile(r"[A-Za-z0-9]{1,20}")
_BOOK_ID = re.compile(r"[A-Za-z0-9\-]{1,30}")
_NAME = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z \-\u00b7.']*")
_PHONE = re.compile(r"\+?[0-9][0-9\- ]{4,28}[0-9]")
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_DATE_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}")
_INT_TEXT = re.compile(r"[+-]?\d+")


class Validator:
    """Validates user inputs. Every check returns (bool valid, str error)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, min_len=1):
        text = self._text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 20)
        if not ok:
            return ok, error
        if not _NAME.fullmatch(self._text(value)):
            return False, ("Name may contain only Chinese characters, English letters, spaces, "
                           "hyphens, dots or apostrophes.")
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID.fullmatch(text):
            return False, "Book ID may contain only letters, digits and hyphens."
        return True, ""

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        if self._text(value) == "":
            return True, ""
        return self._check_text(value, "Category", 10)

    def validate_publisher(self, value):
        if self._text(value) == "":
            return True, ""
        return self._check_text(value, "Publisher", 30)

    def validate_contact(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if _PHONE.fullmatch(text) or _EMAIL.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value):
        if self._text(value) == "":
            return False, "Date cannot be empty. Use the YYYY-MM-DD format."
        if self.parse_date(value) is None:
            return False, "Invalid date. Use the YYYY-MM-DD format with a real calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        number = self.parse_int(value)
        if number is None:
            return False, "Value must be a whole number."
        if number < 0:
            return False, "Value must not be negative."
        return True, ""

    def parse_date(self, value):
        """Return a datetime.date for a valid YYYY-MM-DD string, otherwise None."""
        text = self._text(value)
        if not _DATE_TEXT.fullmatch(text):
            return None
        try:
            return datetime.datetime.strptime(text, "%Y-%m-%d").date()
        except ValueError:
            return None

    def parse_int(self, value):
        """Return an int for integer-like input, otherwise None."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value
        text = self._text(value)
        if not _INT_TEXT.fullmatch(text):
            return None
        return int(text)


validator = Validator()
