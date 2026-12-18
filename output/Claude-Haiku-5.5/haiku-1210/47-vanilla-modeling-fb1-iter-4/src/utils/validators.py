"""Input validation rules shared by services and the command-line interface.

Every public validation method returns a tuple ``(is_valid, error_message)``.
"""
import datetime
import re


class Validator:
    """Validates student IDs, passwords, book data, dates and quantities."""

    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]{1,20}$")
    NAME_PATTERN = re.compile(r"^[\w .'\-·]+$")
    CONTACT_PATTERN = re.compile(r"^[\w .@+()\-]+$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]*$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    QUANTITY_PATTERN = re.compile(r"^\d{1,9}$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _blank(value):
        return value is None or str(value).strip() == ""

    def _check_text(self, value, label, max_length, required=True):
        if self._blank(value):
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        text = str(value)
        if len(text.strip()) > max_length:
            return False, f"{label} must not exceed {max_length} characters."
        if self.CONTROL_PATTERN.search(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        """Student ID: 1-20 letters or digits, not empty."""
        if self._blank(value):
            return False, "Student ID cannot be empty."
        text = str(value)
        if len(text) > 20:
            return False, "Student ID must not exceed 20 characters."
        if not self.STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may only contain letters and digits (1-20 characters)."
        return True, ""

    def validate_name(self, value):
        """Name: 1-20 characters; Chinese and English letters allowed."""
        ok, error = self._check_text(value, "Name", 20)
        if not ok:
            return ok, error
        if not self.NAME_PATTERN.match(str(value).strip()):
            return False, "Name may only contain letters, digits, spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_password(self, value):
        """Password: 6-32 characters, not empty."""
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        length = len(str(value))
        if length < 6:
            return False, "Password must be at least 6 characters long."
        if length > 32:
            return False, "Password must not exceed 32 characters."
        return True, ""

    def validate_contact(self, value):
        """Contact information (phone or email): optional, up to 30 characters."""
        if self._blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information must not exceed 30 characters."
        if not self.CONTACT_PATTERN.match(text):
            return False, "Contact may only contain letters, digits, spaces and . @ + - ( )."
        return True, ""

    def validate_book_id(self, value):
        """Book ID: 1-30 characters (ISBN format recommended)."""
        if self._blank(value):
            return False, "Book ID cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not self.BOOK_ID_PATTERN.match(text):
            return False, "Book ID may only contain letters, digits, hyphens, dots and underscores."
        return True, ""

    def validate_book_name(self, value):
        """Book title: required, 1-30 characters."""
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        """Author: required, 1-20 characters."""
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        """Category: optional, up to 10 characters."""
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        """Publisher: optional, up to 30 characters."""
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        """Date: must be a valid calendar date in YYYY-MM-DD format."""
        if self._blank(value):
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self.DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD (for example 2024-05-31)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_quantity(self, value):
        """Quantity: non-negative integer."""
        if value is None or isinstance(value, bool):
            return False, "Quantity must be a non-negative integer."
        if isinstance(value, int):
            if value < 0:
                return False, "Quantity must be a non-negative integer."
            return True, ""
        text = str(value).strip()
        if not self.QUANTITY_PATTERN.match(text):
            return False, "Quantity must be a non-negative integer (digits only)."
        return True, ""


validator = Validator()
