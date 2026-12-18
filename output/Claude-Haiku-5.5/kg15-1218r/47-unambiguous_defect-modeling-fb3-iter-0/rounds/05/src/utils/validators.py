"""Input validation rules for user-supplied data."""

import re
from datetime import date


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    NAME_RE = re.compile(r"[\w .'\-]+")
    DATE_RE = re.compile(
        r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?"
    )
    TEL_RE = re.compile(
        r"(?:\+?\d[\d\- ()]{4,28}\d)|(?:[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})"
    )
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    SYMBOL_RE = re.compile(r"[<>{}\[\]|\\^`;]")

    @staticmethod
    def _clean(value):
        if value is None:
            return ""
        return str(value).strip()

    def _check_text(self, value, label, min_len, max_len, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains invalid control characters."
        if self.SYMBOL_RE.search(text):
            return False, f"{label} contains unsupported symbols."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID must be at least 4 characters long."
        if len(text) > 10:
            return False, "Student ID must be at most 10 characters long."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 20:
            return False, "Password must be at most 20 characters long."
        if text != text.strip():
            return False, "Password cannot start or end with spaces."
        if self.CONTROL_RE.search(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        ok, error = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, error
        if not self.NAME_RE.fullmatch(self._clean(value)):
            return False, "Name may only contain letters, digits, spaces, '.', '-' and apostrophes."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters long."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters long."
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_date(self, value):
        """
        Optional date check. An empty value is valid because dates such as the
        publication time are optional. Otherwise the value must be YYYY-MM-DD
        (also accepting '/' or '.' separators, unpadded month/day and an optional time),
        and the calendar date must exist.
        """
        if isinstance(value, date):
            return True, ""
        text = self._clean(value)
        if not text:
            return True, ""
        match = self.DATE_RE.fullmatch(text)
        if not match:
            return False, "Invalid date format. Use YYYY-MM-DD."
        year, month, day = (int(part) for part in match.groups())
        try:
            date(year, month, day)
        except ValueError:
            return False, "Invalid date: this date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Value", max_value=1000000):
        text = self._clean(value)
        if not re.fullmatch(r"\d+", text):
            return False, f"{label} must be a non-negative whole number."
        if int(text) > max_value:
            return False, f"{label} must not exceed {max_value}."
        return True, ""


validator = Validator()
