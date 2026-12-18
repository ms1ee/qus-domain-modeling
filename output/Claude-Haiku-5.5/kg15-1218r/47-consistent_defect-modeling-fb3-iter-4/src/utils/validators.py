"""Input validation helpers. Every method returns (is_valid, error_message)."""
import datetime
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_ALNUM = re.compile(r"^[A-Za-z0-9]+$")
_NAME = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z ]*$")
_PHONE = re.compile(r"^\+?[0-9][0-9\- ]*$")
_EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_BOOK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]*$")
_QUANTITY = re.compile(r"^\d+$")


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class Validator:
    """Validation rules for user and book input."""

    def _required_text(self, value, label: str, max_len: int, min_len: int = 1) -> tuple[bool, str]:
        text = _text(value)
        if not text:
            return False, f"{label} cannot be empty."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        return True, ""

    def _optional_text(self, value, label: str, max_len: int) -> tuple[bool, str]:
        text = _text(value)
        if not text:
            return True, ""
        return self._required_text(text, label, max_len)

    def validate_student_id(self, value) -> tuple[bool, str]:
        valid, message = self._required_text(value, "Student ID", 20)
        if not valid:
            return valid, message
        if not _ALNUM.match(_text(value)):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value) -> tuple[bool, str]:
        valid, message = self._required_text(value, "Name", 20)
        if not valid:
            return valid, message
        if not _NAME.match(_text(value)):
            return False, "Name may only contain Chinese characters, English letters and spaces."
        return True, ""

    def validate_password(self, value) -> tuple[bool, str]:
        if value is None:
            return False, "Password cannot be empty."
        if not isinstance(value, str):
            value = str(value)
        if value.strip() == "":
            return False, "Password cannot be empty."
        if _CONTROL_CHARS.search(value):
            return False, "Password contains illegal control characters."
        if len(value) < 6:
            return False, "Password must be at least 6 characters."
        if len(value) > 40:
            return False, "Password must be at most 40 characters."
        return True, ""

    def validate_tel(self, value) -> tuple[bool, str]:
        text = _text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if _PHONE.match(text) or _EMAIL.match(text):
            return True, ""
        return False, "Contact must be a phone number (digits, +, -, spaces) or an email address."

    def validate_book_id(self, value) -> tuple[bool, str]:
        valid, message = self._required_text(value, "Book ID", 30)
        if not valid:
            return valid, message
        if not _BOOK_ID.match(_text(value)):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value) -> tuple[bool, str]:
        return self._required_text(value, "Book title", 30)

    def validate_author(self, value) -> tuple[bool, str]:
        return self._required_text(value, "Author", 20)

    def validate_category(self, value) -> tuple[bool, str]:
        return self._optional_text(value, "Category", 10)

    def validate_publisher(self, value) -> tuple[bool, str]:
        return self._optional_text(value, "Publisher", 30)

    def validate_date(self, value, required: bool = True) -> tuple[bool, str]:
        text = _text(value)
        if not text:
            if required:
                return False, "Date cannot be empty (use YYYY-MM-DD)."
            return True, ""
        if not _DATE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_quantity(self, value) -> tuple[bool, str]:
        text = _text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not _QUANTITY.match(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Quantity is too large (maximum 100000)."
        return True, ""


validator = Validator()
