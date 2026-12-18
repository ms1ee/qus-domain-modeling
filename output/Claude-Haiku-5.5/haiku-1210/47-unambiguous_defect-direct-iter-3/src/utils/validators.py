"""Input validation rules. Each validator returns (bool valid, str error)."""
import re
from datetime import datetime


class Validator:
    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    NAME_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
    CONTACT_RE = re.compile(r"^[0-9A-Za-z+\-() .@]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    STOCK_RE = re.compile(r"^\d+$")
    FORBIDDEN_CHARS = set(";<>`\\|{}\"")

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _has_illegal(self, text):
        return any(ch in self.FORBIDDEN_CHARS or ord(ch) < 32 for ch in text)

    def _check_text(self, value, label, min_len, max_len, required=True):
        text = self._text(value)
        if not text:
            return (False, f"{label} cannot be empty.") if required else (True, "")
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self._has_illegal(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if not 4 <= len(text) <= 10:
            return False, "Student ID must be 4-10 characters long."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password must be at most 32 characters long."
        if any(ch.isspace() for ch in text):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        text = self._text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 1-20 characters long."
        if not self.NAME_RE.match(text):
            return False, ("Name may only contain letters, Chinese characters, spaces, "
                           "dots, hyphens and apostrophes.")
        return True, ""

    def validate_contact(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters long."
        if not self.CONTACT_RE.match(text):
            return False, "Contact may only contain digits, letters, + - ( ) . @ and spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 1-30 characters long."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_search_keyword(self, value):
        return self._check_text(value, "Keyword", 1, 30)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "This date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self._text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.STOCK_RE.match(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 100000:
            return False, "Quantity is too large (maximum 100000)."
        return True, ""


validator = Validator()
