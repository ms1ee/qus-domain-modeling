"""Input validation rules for user, book and circulation data."""

import re
from datetime import datetime

# Characters that are never accepted in free-text fields.
ILLEGAL_CHARS = set('<>;"\\|{}[]$%=*`^~#@')


class Validator:
    """Validates user input. Every method returns (bool valid, str error)."""

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    @staticmethod
    def _has_illegal(text):
        return any(ch in ILLEGAL_CHARS or ord(ch) < 32 for ch in text)

    # ----- user data -------------------------------------------------------

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 4:
            return False, "Student ID must be at least 4 characters."
        if len(text) > 20:
            return False, "Student ID must not exceed 20 characters."
        if not (text.isascii() and text.isalnum()):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must not exceed 20 characters."
        if self._has_illegal(text) or not re.fullmatch(
            r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .\-]*", text
        ):
            return False, "Name may only contain Chinese or English letters, spaces, dots and hyphens."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Password cannot be empty."
        if any(ch.isspace() for ch in raw):
            return False, "Password cannot contain spaces."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters."
        if len(raw) > 20:
            return False, "Password must not exceed 20 characters."
        return True, ""

    def validate_contact(self, value):
        """Optional phone number or email address."""
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must not exceed 30 characters."
        if re.fullmatch(r"\+?\d[\d\- ]{4,28}\d", text):
            return True, ""
        if re.fullmatch(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+", text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    # ----- dates -----------------------------------------------------------

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    # ----- book data -------------------------------------------------------

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not re.fullmatch(r"[A-Za-z0-9\-]+", text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = self._text(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must not exceed 30 characters."
        if self._has_illegal(text):
            return False, "Book title contains illegal characters."
        return True, ""

    def validate_author(self, value):
        text = self._text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must not exceed 20 characters."
        if self._has_illegal(text):
            return False, "Author contains illegal characters."
        return True, ""

    def validate_category(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category must not exceed 10 characters."
        if self._has_illegal(text):
            return False, "Category contains illegal characters."
        return True, ""

    def validate_publisher(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher must not exceed 30 characters."
        if self._has_illegal(text):
            return False, "Publisher contains illegal characters."
        return True, ""

    def parse_non_negative_int(self, value):
        """Return the integer value, or None if the value is not a non-negative integer."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value >= 0 else None
        text = self._text(value)
        if not re.fullmatch(r"\d+", text):
            return None
        return int(text)

    def validate_stock(self, value):
        if self._text(value) == "":
            return False, "Stock quantity cannot be empty."
        if self.parse_non_negative_int(value) is None:
            return False, "Stock quantity must be a non-negative whole number."
        return True, ""

    def validate_search_keyword(self, value):
        text = self._text(value)
        if not text:
            return False, "Keyword cannot be empty."
        if len(text) > 30:
            return False, "Keyword must not exceed 30 characters."
        if self._has_illegal(text):
            return False, "Keyword contains illegal characters."
        return True, ""


validator = Validator()
