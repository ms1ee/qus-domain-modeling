"""Input validation rules shared by the services and the command-line interface."""
import datetime
import re


class Validator:
    """Every validation method returns a tuple (is_valid: bool, message: str)."""

    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\- ]*$")
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_PATTERN = re.compile(r"^\d+$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    def _check_text(self, value, label, min_len, max_len, pattern=None, pattern_message=None):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self.CONTROL_PATTERN.search(text):
            return False, f"{label} contains illegal control characters."
        if pattern is not None and not pattern.match(text):
            return False, pattern_message or f"{label} has an invalid format."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 characters, letters and digits only."""
        return self._check_text(value, "Student ID", 1, 20, self.STUDENT_ID_PATTERN,
                                "Student ID may only contain letters and digits (no special characters).")

    def validate_name(self, value):
        """Name: 1-20 characters, Chinese characters or English letters."""
        return self._check_text(value, "Name", 1, 20, self.NAME_PATTERN,
                                "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens.")

    def validate_password(self, value):
        """Password: 6-32 characters, not empty."""
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        if self.CONTROL_PATTERN.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_tel(self, value):
        """Contact information: 1-30 characters, phone number or e-mail address."""
        ok, message = self._check_text(value, "Contact", 1, 30)
        if not ok:
            return ok, message
        text = str(value).strip()
        if self.PHONE_PATTERN.match(text) or self.EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_date(self, value):
        """Date: must use YYYY-MM-DD and be a real calendar date."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.date.fromisoformat(text)
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: 1-30 characters, letters, digits and hyphens (ISBN style)."""
        return self._check_text(value, "Book ID", 1, 30, self.BOOK_ID_PATTERN,
                                "Book ID may only contain letters, digits and hyphens.")

    def validate_book_name(self, value):
        """Book title: 1-30 characters."""
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        """Author: 1-20 characters."""
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        """Category: 1-10 characters."""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Publisher: 1-30 characters."""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_stock(self, value):
        """Stock quantity: non-negative integer."""
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not self.STOCK_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is unrealistically large (maximum 1000000)."
        return True, ""


validator = Validator()
