"""Input validation helpers used by services and the command-line interface."""
import re
from datetime import datetime

FORBIDDEN_TEXT_CHARS = set("<>{}|\\^~`;\"")


class Validator:
    MAX_PASSWORD_LENGTH = 64
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    NAME_RE = re.compile(r"[\w .'\-]+")
    PHONE_RE = re.compile(r"\+?[0-9][0-9 \-]{4,28}[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")

    @staticmethod
    def _blank(value):
        return value is None or str(value).strip() == ""

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def validate_text(self, value, label, max_len, required=True):
        """Generic text rule: length limit, no control characters, no forbidden symbols."""
        if self._blank(value):
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        text = str(value).strip()
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters (you entered {len(text)})."
        if self._has_control_chars(text):
            return False, f"{label} contains invalid control characters."
        bad = sorted({ch for ch in text if ch in FORBIDDEN_TEXT_CHARS})
        if bad:
            return False, f"{label} contains unsupported symbols: {' '.join(bad)}"
        return True, ""

    def validate_student_id(self, value):
        if self._blank(value):
            return False, "Student ID cannot be empty."
        text = str(value)
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if self._has_control_chars(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self.validate_text(value, "Name", 20, required=True)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(str(value).strip()):
            return False, ("Name may only contain letters (English or Chinese), digits, "
                           "spaces, dots, hyphens and apostrophes.")
        return True, ""

    def validate_contact(self, value):
        """Optional phone number or e-mail address (max 30 characters)."""
        if self._blank(value):
            return True, ""
        text = str(value).strip()
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        if self._blank(value):
            return False, "Book ID cannot be empty."
        text = str(value).strip()
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 30, required=True)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20, required=True)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        """Strict YYYY-MM-DD format with a real calendar date."""
        if self._blank(value):
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = str(value).strip()
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-05-01)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please check the day and month values."
        return True, ""

    def validate_optional_date(self, value):
        if self._blank(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        """Non-negative whole number."""
        if self._blank(value):
            return False, "Stock quantity cannot be empty."
        try:
            number = int(str(value).strip())
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 1000000:
            return False, "Stock quantity is unrealistically large (maximum 1000000)."
        return True, ""

    validate_non_negative_int = validate_stock


validator = Validator()
