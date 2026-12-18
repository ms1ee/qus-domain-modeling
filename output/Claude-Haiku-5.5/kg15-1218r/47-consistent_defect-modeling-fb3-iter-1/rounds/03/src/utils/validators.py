"""Input validation rules shared by the services and the command-line interface."""
import re
from datetime import datetime


class Validator:
    """Validates user input. Every method returns (is_valid: bool, error_message: str)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z \-.]*$")
    CONTACT_RE = re.compile(r"^[A-Za-z0-9@.+\-() ]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _text(value) -> str:
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password rules from the PRD user data validation section: 6-32 characters, not empty."""
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, '-' and '.'."
        return True, ""

    def validate_contact(self, value):
        """Optional contact information (phone or email)."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not self.CONTACT_RE.match(text):
            return False, "Contact may only contain letters, digits, spaces and @ . + - ( )."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title cannot exceed 30 characters."
        if self.CONTROL_RE.search(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if self.CONTROL_RE.search(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if self.CONTROL_RE.search(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if self.CONTROL_RE.search(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_date(self, value, allow_empty: bool = False):
        """Validate a YYYY-MM-DD date string and check that it is a real calendar date."""
        text = self._text(value)
        if not text:
            if allow_empty:
                return True, ""
            return False, "Date cannot be empty (use YYYY-MM-DD)."
        if not self.DATE_RE.match(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = self._text(value)
        if not re.fullmatch(r"\d+", text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 1000000:
            return False, "Stock quantity is unreasonably large."
        return True, ""

    def to_int(self, value) -> int:
        """Convert an already-validated numeric value to int (0 when not numeric)."""
        text = self._text(value)
        return int(text) if text.isdigit() else 0


validator = Validator()
