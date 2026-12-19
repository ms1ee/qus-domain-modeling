"""Input validation rules for user, book and circulation data.

Every validation method returns a tuple (is_valid: bool, error_message: str).
"""
import re
from datetime import date, datetime


class Validator:
    STUDENT_ID_MIN = 4
    STUDENT_ID_MAX = 10
    PASSWORD_MIN = 6
    PASSWORD_MAX = 20
    NAME_MAX = 20
    TITLE_MAX = 30
    AUTHOR_MAX = 20
    CATEGORY_MAX = 10
    PUBLISHER_MAX = 30
    CONTACT_MAX = 30
    BOOK_ID_MAX = 30

    DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d")

    _STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    _BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    _EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    _PHONE_RE = re.compile(r"^\+?[0-9][0-9 \-]{4,28}[0-9]$")
    _QUANTITY_RE = re.compile(r"^\d{1,6}$")
    _NAME_EXTRA_CHARS = " .'-"

    @staticmethod
    def clean(value):
        """Convert any value to a stripped string ('' for None)."""
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_control_chars(text):
        return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)

    def validate_student_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < self.STUDENT_ID_MIN:
            return False, f"Student ID is too short (minimum {self.STUDENT_ID_MIN} characters)."
        if len(text) > self.STUDENT_ID_MAX:
            return False, f"Student ID is too long (maximum {self.STUDENT_ID_MAX} characters)."
        if not self._STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        if len(text) < self.PASSWORD_MIN:
            return False, f"Password is too short (minimum {self.PASSWORD_MIN} characters)."
        if len(text) > self.PASSWORD_MAX:
            return False, f"Password is too long (maximum {self.PASSWORD_MAX} characters)."
        return True, ""

    def validate_name(self, value):
        text = self.clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > self.NAME_MAX:
            return False, f"Name is too long (maximum {self.NAME_MAX} characters)."
        if not all(ch.isalpha() or ch in self._NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_contact(self, value):
        """Contact is optional; when given it must be a phone number or an e-mail address."""
        text = self.clean(value)
        if not text:
            return True, ""
        if len(text) > self.CONTACT_MAX:
            return False, f"Contact is too long (maximum {self.CONTACT_MAX} characters)."
        if self._EMAIL_RE.match(text) or self._PHONE_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > self.BOOK_ID_MAX:
            return False, f"Book ID is too long (maximum {self.BOOK_ID_MAX} characters)."
        if not self._BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = self.clean(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > self.TITLE_MAX:
            return False, f"Book title is too long (maximum {self.TITLE_MAX} characters)."
        if self._has_control_chars(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = self.clean(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > self.AUTHOR_MAX:
            return False, f"Author name is too long (maximum {self.AUTHOR_MAX} characters)."
        if self._has_control_chars(text):
            return False, "Author name contains invalid control characters."
        return True, ""

    def validate_optional_text(self, value, field, max_len):
        text = self.clean(value)
        if not text:
            return True, ""
        if len(text) > max_len:
            return False, f"{field} is too long (maximum {max_len} characters)."
        if self._has_control_chars(text):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def normalize_date(self, value):
        """Return the date as 'YYYY-MM-DD', or None if it is not a valid date."""
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        text = self.clean(value)
        if not text:
            return None
        for fmt in self.DATE_FORMATS:
            try:
                return datetime.strptime(text, fmt).date().isoformat()
            except ValueError:
                continue
        return None

    def validate_date(self, value):
        """Validate a standard date (YYYY-MM-DD, also YYYY/MM/DD) including calendar validity."""
        if isinstance(value, (date, datetime)):
            return True, ""
        text = self.clean(value)
        if not text:
            return False, "Date cannot be empty (use the standard format YYYY-MM-DD)."
        if self.normalize_date(text) is None:
            return False, "Invalid date. Use the standard format YYYY-MM-DD and make sure the date exists."
        return True, ""

    def validate_optional_date(self, value):
        if isinstance(value, (date, datetime)):
            return True, ""
        if not self.clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_quantity(self, value):
        """Stock quantities must be non-negative whole numbers."""
        text = self.clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self._QUANTITY_RE.match(text):
            return False, "Quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""


validator = Validator()
