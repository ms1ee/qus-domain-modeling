"""Input validation helpers shared by all layers.

Every validation method returns a tuple (bool valid, str error_message).
"""
import datetime
import re


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    TEL_PATTERN = re.compile(r"^[A-Za-z0-9+@._ \-]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9_\-]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    HASH_PATTERN = re.compile(r"^[0-9a-fA-F]{32}$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
    STOCK_PATTERN = re.compile(r"^\d+$")

    def _check_text(self, value, field, min_len, max_len, pattern=None, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if self.CONTROL_PATTERN.search(text):
            return False, f"{field} contains illegal control characters."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be between {min_len} and {max_len} characters long."
        if pattern is not None and not pattern.match(text):
            return False, f"{field} contains invalid characters."
        return True, ""

    def validate_student_id(self, value):
        return self._check_text(value, "Student ID", 1, 30, self.STUDENT_ID_PATTERN)

    def validate_password(self, value):
        if value is None or value == "":
            return False, "Password cannot be empty."
        if self.CONTROL_PATTERN.search(value):
            return False, "Password contains illegal control characters."
        if len(value) < 6:
            return False, "Password must be at least 6 characters long."
        if len(value) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 1, 20, self.NAME_PATTERN)

    def validate_tel(self, value, required=False):
        return self._check_text(value, "Contact", 1, 30, self.TEL_PATTERN, required=required)

    def validate_book_id(self, value):
        return self._check_text(value, "Book ID", 1, 30, self.BOOK_ID_PATTERN)

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value, required=True):
        """Validate a YYYY-MM-DD date string that must be a real calendar date."""
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, "Date cannot be empty (format YYYY-MM-DD)."
            return True, ""
        if not self.DATE_PATTERN.match(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
