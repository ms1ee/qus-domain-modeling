"""Input validation. Every validator returns a tuple (is_valid, error_message)."""

import re
from datetime import datetime

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*")
    PHONE_RE = re.compile(r"\+?[0-9][0-9 \-]{4,28}[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_RE = re.compile(r"\d+")
    HAS_LETTER_RE = re.compile(r"[A-Za-z]")
    HAS_DIGIT_RE = re.compile(r"[0-9]")

    def _text_length(self, value, label, min_len, max_len, required=True):
        text = "" if value is None else str(value)
        if text.strip() == "":
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be between {min_len} and {max_len} characters long."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, err = self._text_length(value, "Student ID", 1, 20)
        if not ok:
            return ok, err
        if not self.STUDENT_ID_RE.fullmatch(str(value).strip()):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_name(self, value):
        ok, err = self._text_length(value, "Name", 1, 20)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(str(value).strip()):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        """Length 6-40 characters, not empty, and strong: at least one letter and one digit."""
        text = "" if value is None else str(value)
        if text == "" or text.strip() == "":
            return False, "Password cannot be empty. Length must be 6-40 characters."
        if len(text) < 6:
            return False, "Password is too short: it must be 6-40 characters long (minimum 6)."
        if len(text) > 40:
            return False, "Password is too long: it must be 6-40 characters long (maximum 40)."
        if _CONTROL_CHARS.search(text):
            return False, "Password contains illegal control characters."
        if not (self.HAS_LETTER_RE.search(text) and self.HAS_DIGIT_RE.search(text)):
            return False, "Password is too weak: it must contain at least one letter and one digit."
        return True, ""

    def validate_tel(self, value):
        ok, err = self._text_length(value, "Contact", 1, 30)
        if not ok:
            return ok, err
        text = str(value).strip()
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        ok, err = self._text_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not self.BOOK_ID_RE.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_title(self, value):
        return self._text_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text_length(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text_length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._text_length(value, "Publisher", 1, 30)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if text == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_non_negative_int(self, value, label="Value"):
        text = "" if value is None else str(value).strip()
        if not self.INT_RE.fullmatch(text):
            return False, f"{label} must be a non-negative whole number."
        return True, ""

    def validate_admin_flag(self, value):
        text = "" if value is None else str(value).strip()
        if text not in ("0", "1"):
            return False, "Enter 1 for administrator or 0 for regular user."
        return True, ""


validator = Validator()
