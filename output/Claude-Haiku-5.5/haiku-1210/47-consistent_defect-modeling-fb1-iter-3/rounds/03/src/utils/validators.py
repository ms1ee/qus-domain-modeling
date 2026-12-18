"""Input validation rules for user and book data."""
import datetime
import re


class Validator:
    """Validates user input. Every validate_* method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    TEL_RE = re.compile(r"[0-9A-Za-z+\-\s().@]+")
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_RE = re.compile(r"[0-9]+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _check_length(self, text, label, min_len, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        ok, msg = self._check_length(text, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if len(text) == 0:
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        text = self._clean(value)
        ok, msg = self._check_length(text, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_length(self._clean(value), "Book title", 1, 30)

    def validate_book_id(self, value):
        text = self._clean(value)
        ok, msg = self._check_length(text, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_author(self, value):
        return self._check_length(self._clean(value), "Author", 1, 20)

    def validate_category(self, value):
        return self._check_length(self._clean(value), "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_length(self._clean(value), "Publisher", 1, 30)

    def validate_tel(self, value):
        text = self._clean(value)
        ok, msg = self._check_length(text, "Contact", 1, 30)
        if not ok:
            return ok, msg
        if not self.TEL_RE.fullmatch(text):
            return False, "Contact may only contain phone digits or a valid e-mail address characters."
        return True, ""

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def parse_non_negative_int(self, value):
        """Returns (valid, number, error)."""
        text = self._clean(value)
        if not self.INT_RE.fullmatch(text):
            return False, 0, "Must be a non-negative whole number."
        number = int(text)
        if number > 1_000_000_000:
            return False, 0, "Value is too large."
        return True, number, ""

    def validate_non_negative_int(self, value):
        ok, _number, msg = self.parse_non_negative_int(value)
        return ok, msg


validator = Validator()
