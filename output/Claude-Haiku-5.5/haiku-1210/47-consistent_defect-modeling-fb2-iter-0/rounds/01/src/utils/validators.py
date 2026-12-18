"""Input validation helpers. Every validator returns (bool valid, str error)."""
import datetime
import re


class Validator:
    """Validates user-entered values against the PRD rules."""

    _ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
    _NAME_PATTERN = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    _PHONE_PATTERN = re.compile(r"\+?[0-9][0-9 \-()]{4,28}")
    _EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
    _BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-_.]*")
    _DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
    _CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    def _text(self, value, field, min_len, max_len, optional=False):
        if value is None:
            value = ""
        if not isinstance(value, str):
            return False, f"{field} must be text."
        text = value.strip()
        if not text:
            if optional:
                return True, ""
            return False, f"{field} cannot be empty."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if self._CONTROL_PATTERN.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        valid, message = self._text(value, "Student ID", 1, 20)
        if not valid:
            return valid, message
        if not self._ID_PATTERN.fullmatch(value.strip()):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        if not isinstance(value, str) or value.strip() == "":
            return False, "Password cannot be empty."
        if len(value) < 6:
            return False, "Password must be at least 6 characters."
        if len(value) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        valid, message = self._text(value, "Name", 1, 20)
        if not valid:
            return valid, message
        if not self._NAME_PATTERN.fullmatch(value.strip()):
            return False, "Name may only contain letters, Chinese characters, spaces, '.', ''' and '-'."
        return True, ""

    def validate_tel(self, value):
        valid, message = self._text(value, "Contact", 1, 30, optional=True)
        if not valid:
            return valid, message
        text = (value or "").strip()
        if not text:
            return True, ""
        if self._PHONE_PATTERN.fullmatch(text) or self._EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        valid, message = self._text(value, "Book ID", 1, 30)
        if not valid:
            return valid, message
        if not self._BOOK_ID_PATTERN.fullmatch(value.strip()):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text(value, "Category", 1, 10, optional=True)

    def validate_publisher(self, value):
        return self._text(value, "Publisher", 1, 30, optional=True)

    def validate_keyword(self, value):
        return self._text(value, "Search keyword", 1, 30)

    def validate_date(self, value):
        if not isinstance(value, str):
            return False, "Date must be in YYYY-MM-DD format."
        text = value.strip()
        if not self._DATE_PATTERN.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format (e.g. 2024-05-01)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value):
        text = "" if value is None else str(value).strip()
        if not re.fullmatch(r"\d{1,9}", text):
            return False, "Quantity must be a non-negative whole number (up to 9 digits)."
        return True, ""


validator = Validator()
