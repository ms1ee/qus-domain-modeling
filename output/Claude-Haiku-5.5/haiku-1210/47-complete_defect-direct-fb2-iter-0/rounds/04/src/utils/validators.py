"""Input validation rules for user and book data and for command-line input."""
import datetime
import re


class Validator:
    """Validates user input. Every method returns (bool valid, str error_message)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\w\s.'\-]+")
    TEL_RE = re.compile(r"\+?[0-9][0-9\-() ]{3,28}[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    INT_RE = re.compile(r"[0-9]{1,9}")
    MIN_PASSWORD_LENGTH = 8
    MAX_PASSWORD_LENGTH = 64
    COMMON_PASSWORDS = {
        "password", "password1", "12345678", "123456789", "123456", "111111", "000000",
        "123123", "qwerty", "qwerty123", "abc123", "abc12345", "letmein", "iloveyou",
    }

    @staticmethod
    def _text(value):
        return "" if value is None else str(value)

    def validate_text(self, value, label, max_length, required=True, pattern=None):
        """Generic text validation: control characters, emptiness, length and allowed characters."""
        text = self._text(value)
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        stripped = text.strip()
        if not stripped:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(stripped) > max_length:
            return False, f"{label} must be at most {max_length} characters."
        if pattern is not None and not pattern.fullmatch(stripped):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        return self.validate_text(value, "Student ID", 20, True, self.STUDENT_ID_RE)

    def validate_name(self, value):
        return self.validate_text(value, "Name", 20, True, self.NAME_RE)

    def validate_password(self, value):
        """Password must be non-empty, 8-64 characters, contain letters and digits, and not be a common password."""
        text = self._text(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if self.CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < self.MIN_PASSWORD_LENGTH:
            return False, f"Password must be at least {self.MIN_PASSWORD_LENGTH} characters."
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if text.lower() in self.COMMON_PASSWORDS:
            return False, "Password is too common. Choose a stronger password."
        if not re.search(r"[A-Za-z]", text) or not re.search(r"[0-9]", text):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or email address, up to 30 characters."""
        text = self._text(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if self.TEL_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        return self.validate_text(value, "Book ID", 30, True, self.BOOK_ID_RE)

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 30, True)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20, True)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, False)

    def validate_date(self, value):
        """Date must be in YYYY-MM-DD format and be a real calendar date."""
        text = self._text(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the day and month."
        return True, ""

    def validate_optional_date(self, value):
        text = self._text(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_non_negative_int(self, value, label="Quantity"):
        text = self._text(value).strip()
        if not self.INT_RE.fullmatch(text):
            return False, f"{label} must be a non-negative whole number."
        return True, ""

    def validate_role(self, value):
        text = self._text(value).strip()
        if text in ("0", "1"):
            return True, ""
        return False, "Role must be 0 (regular user) or 1 (administrator)."


validator = Validator()
