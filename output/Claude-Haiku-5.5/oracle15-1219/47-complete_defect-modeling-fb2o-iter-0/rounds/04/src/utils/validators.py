"""Input validation rules for user-entered data."""
import datetime
import re


class Validator:
    """Validates user input. Every method returns (is_valid: bool, error_message: str)."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-·]*$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    TEL_RE = re.compile(r"^[0-9A-Za-z+\-()@. ]+$")
    FORBIDDEN_TEXT_RE = re.compile(r"[\x00-\x1f\x7f<>{}\\|`;]")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    PASSWORD_MIN_LENGTH = 8
    PASSWORD_MAX_LENGTH = 64
    COMMON_PASSWORDS = frozenset({
        "password", "password1", "password12", "password123", "password1234",
        "12345678", "123456789", "1234567890", "qwerty123", "qwerty1234",
        "abc12345", "abcd1234", "letmein1", "welcome1", "admin123", "iloveyou1",
        "11111111", "00000000", "passw0rd", "p@ssword1",
    })

    @staticmethod
    def _blank(value):
        return value is None or str(value).strip() == ""

    def _check_text(self, value, field, max_len):
        text = str(value).strip()
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if self.FORBIDDEN_TEXT_RE.search(text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        if self._blank(value):
            return False, "Student ID cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password strength: non-empty, 8-64 characters, no whitespace, at least one letter and
        one digit, and not a commonly used weak password."""
        if self._blank(value):
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < self.PASSWORD_MIN_LENGTH:
            return False, f"Password is too weak: it must be at least {self.PASSWORD_MIN_LENGTH} characters long."
        if len(text) > self.PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {self.PASSWORD_MAX_LENGTH} characters."
        if re.search(r"\s", text):
            return False, "Password cannot contain spaces."
        if not re.search(r"[A-Za-z]", text) or not re.search(r"[0-9]", text):
            return False, "Password is too weak: it must contain at least one letter and one digit."
        if text.lower() in self.COMMON_PASSWORDS:
            return False, "Password is too common. Please choose a less predictable password."
        return True, ""

    def validate_name(self, value):
        if self._blank(value):
            return False, "Name cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Name must be 1-20 characters."
        if not self.NAME_RE.match(text):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_book_title(self, value):
        if self._blank(value):
            return False, "Book title cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book title must be 1-30 characters."
        return self._check_text(text, "Book title", 30)

    def validate_author(self, value):
        if self._blank(value):
            return False, "Author cannot be empty."
        text = str(value).strip()
        if len(text) > 20:
            return False, "Author must be 1-20 characters."
        return self._check_text(text, "Author", 20)

    def validate_book_id(self, value):
        if self._blank(value):
            return False, "Book ID cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_category(self, value):
        if self._blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 10:
            return False, "Category must be at most 10 characters."
        return self._check_text(text, "Category", 10)

    def validate_publisher(self, value):
        if self._blank(value):
            return True, ""
        return self._check_text(str(value).strip(), "Publisher", 30)

    def validate_tel(self, value):
        if self._blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if not self.TEL_RE.match(text):
            return False, "Contact information may only contain phone or email characters."
        return True, ""

    def validate_date(self, value):
        if self._blank(value):
            return False, "Date cannot be empty (format: YYYY-MM-DD)."
        text = str(value).strip()
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the month and day values."
        return True, ""

    def validate_optional_date(self, value):
        if self._blank(value):
            return True, ""
        return self.validate_date(value)

    def parse_int(self, value):
        """Return the value as a non-negative int, or None if it is not one."""
        try:
            number = int(str(value).strip())
        except (TypeError, ValueError):
            return None
        return number if number >= 0 else None

    def validate_stock(self, value):
        if self._blank(value):
            return False, "Stock quantity cannot be empty."
        if self.parse_int(value) is None:
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
