"""Input validation rules for users, books and circulation data."""
import datetime
import re

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\w .\-']+")
    TEL_RE = re.compile(r"[0-9A-Za-z+\-() @._]+")
    BOOK_ID_RE = re.compile(r"[0-9A-Za-z\-_.]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    STOCK_RE = re.compile(r"\d+")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def _check_length(self, value, label, min_len, max_len):
        text = self._text(value)
        if not text.strip():
            return False, f"{label} cannot be empty."
        if _CONTROL_CHARS.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 characters, letters and digits only."""
        ok, err = self._check_length(value, "Student ID", 1, 20)
        if not ok:
            return ok, err
        if not self.STUDENT_ID_RE.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        """Password: 6-32 characters, matching the 32-character password storage rules (Section 3.2.1)."""
        return self._check_length(value, "Password", 6, 32)

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese or English letters, spaces, dots, hyphens, apostrophes."""
        ok, err = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(self._text(value)):
            return False, "Name may only contain letters, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_tel(self, value):
        """Contact information: 1-30 characters, phone or e-mail characters."""
        ok, err = self._check_length(value, "Contact", 1, 30)
        if not ok:
            return ok, err
        if not self.TEL_RE.fullmatch(self._text(value)):
            return False, "Contact may only contain phone or e-mail characters."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, ISBN-style characters recommended."""
        ok, err = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not self.BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots."
        return True, ""

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value):
        """Category: 1-10 characters."""
        return self._check_length(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Publisher: 1-30 characters."""
        return self._check_length(value, "Publisher", 1, 30)

    def validate_date(self, value):
        """Date: must be YYYY-MM-DD and a real calendar date."""
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty (expected YYYY-MM-DD)."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        """Stock quantity: non-negative integer."""
        text = self._text(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is too large."
        return True, ""


validator = Validator()
