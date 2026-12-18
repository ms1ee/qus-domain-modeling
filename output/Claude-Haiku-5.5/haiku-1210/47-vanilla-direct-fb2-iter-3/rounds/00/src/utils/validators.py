"""Input validation helpers. All validators return (is_valid, error_message)."""

import datetime
import re


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    TEL_RE = re.compile(r"[0-9A-Za-z+()\-. @]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def _check_text(self, value, label, min_len, max_len, required):
        text = self._text(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text.strip():
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = self._text(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact information contains illegal characters."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30, True)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20, True)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, False)

    def validate_date(self, value):
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not self._text(value).strip():
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = self._text(value).strip()
        if not re.fullmatch(r"\d{1,9}", text):
            return False, "Value must be a non-negative integer."
        return True, ""


validator = Validator()
