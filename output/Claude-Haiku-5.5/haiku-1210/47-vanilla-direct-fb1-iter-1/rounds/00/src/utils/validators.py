"""Input validation helpers used by the CLI and the service layer."""
import re
from datetime import datetime

from config.settings import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
TEL_PATTERN = re.compile(r"^[0-9+\-\s()]+$|^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    """Validation rules. Every method returns (is_valid: bool, error_message: str)."""

    def validate_text(self, value, field, max_length, required=True):
        if value is None or value == "":
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if not isinstance(value, str):
            return False, f"{field} must be text."
        if len(value) > max_length:
            return False, f"{field} must be at most {max_length} characters."
        if CONTROL_CHAR_PATTERN.search(value):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        if not isinstance(value, str) or value == "":
            return False, "Student ID cannot be empty."
        if len(value) > 20:
            return False, "Student ID must be 1-20 characters long."
        if not STUDENT_ID_PATTERN.match(value):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if not isinstance(value, str) or value == "":
            return False, "Password cannot be empty."
        if len(value) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(value) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters long."
        return True, ""

    def validate_date(self, value):
        if not isinstance(value, str) or value == "":
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not DATE_PATTERN.match(value):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_name(self, value):
        valid, error = self.validate_text(value, "Name", 20)
        if not valid:
            return valid, error
        if not NAME_PATTERN.match(value):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_book_id(self, value):
        valid, error = self.validate_text(value, "Book ID", 30)
        if not valid:
            return valid, error
        if not BOOK_ID_PATTERN.match(value):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_tel(self, value):
        valid, error = self.validate_text(value, "Contact", 30)
        if not valid:
            return valid, error
        if not TEL_PATTERN.match(value):
            return False, "Contact must be a phone number or an e-mail address."
        return True, ""

    def validate_non_negative_int(self, value):
        try:
            number = int(str(value).strip())
        except ValueError:
            return False, "Must be a whole number."
        if number < 0:
            return False, "Must not be negative."
        return True, ""


validator = Validator()
