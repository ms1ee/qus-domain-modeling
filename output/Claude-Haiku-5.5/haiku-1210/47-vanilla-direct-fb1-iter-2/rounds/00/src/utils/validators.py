"""Input validation helpers. Every validator returns (is_valid, error_message)."""
import datetime
import re

from config.settings import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH


class Validator:
    """Validates user input before it reaches the services layer."""

    _CONTROL = re.compile(r"[\x00-\x1f\x7f]")
    _STUDENT_ID = re.compile(r"[A-Za-z0-9]+")
    _NAME = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    _BOOK_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-]*")
    _CONTACT = re.compile(r"[A-Za-z0-9@.+\-_() ]+")
    _DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
    _DIGITS = re.compile(r"\d+")

    def _check_text(self, value, field, min_len, max_len, optional=False,
                    pattern=None, pattern_msg=""):
        text = "" if value is None else str(value).strip()
        if not text:
            return (True, "") if optional else (False, f"{field} cannot be empty.")
        if self._CONTROL.search(text):
            return False, f"{field} contains illegal control characters."
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{field} must not exceed {max_len} characters."
        if pattern is not None and not pattern.fullmatch(text):
            return False, pattern_msg or f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(
            value, "Student ID", 1, 20, pattern=self._STUDENT_ID,
            pattern_msg="Student ID may only contain letters and digits (1-20 characters).")

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must not exceed {MAX_PASSWORD_LENGTH} characters."
        if self._CONTROL.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(
            value, "Name", 1, 20, pattern=self._NAME,
            pattern_msg="Name may only contain Chinese characters, letters, spaces, "
                        "dots, apostrophes or hyphens.")

    def validate_book_id(self, value):
        return self._check_text(
            value, "Book ID", 1, 30, pattern=self._BOOK_ID,
            pattern_msg="Book ID may only contain letters, digits and hyphens.")

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value, optional=True):
        return self._check_text(value, "Category", 1, 10, optional=optional)

    def validate_publisher(self, value, optional=True):
        return self._check_text(value, "Publisher", 1, 30, optional=optional)

    def validate_contact(self, value, optional=True):
        return self._check_text(
            value, "Contact", 1, 30, optional=optional, pattern=self._CONTACT,
            pattern_msg="Contact may only contain digits, letters and @ . + - _ ( ) "
                        "(phone number or email).")

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not self._DATE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock_quantity(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self._DIGITS.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if len(text) > 9:
            return False, "Stock quantity is too large."
        return True, ""

    def validate_admin_flag(self, value):
        if str(value).strip() in ("0", "1"):
            return True, ""
        return False, "Administrator flag must be 0 or 1."


validator = Validator()
