"""Input validation rules for user-supplied data."""
import re
from datetime import datetime


class Validator:
    """Validates text inputs. Each validate_* method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]+")
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    CONTACT_RE = re.compile(r"[0-9A-Za-z+\-_.@() ]+")
    FORBIDDEN_RE = re.compile(r"[<>{}\[\]\\;|`]|[\x00-\x1f\x7f]")
    MAX_STOCK = 100000

    @staticmethod
    def clean(value) -> str:
        """Convert a raw value to a stripped string ('' for None)."""
        if value is None:
            return ""
        return str(value).strip()

    def _text(self, value, field, min_len, max_len, required=True):
        text = self.clean(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters (you entered {len(text)})."
        if self.FORBIDDEN_RE.search(text):
            return False, f"{field} contains illegal characters (< > { } [ ] \\ ; | ` are not allowed)."
        return True, ""

    def validate_student_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 3:
            return False, "Student ID is too short (minimum 3 characters)."
        if len(text) > 20:
            return False, "Student ID is too long (maximum 20 characters)."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(text) > 20:
            return False, "Password is too long (maximum 20 characters)."
        return True, ""

    def validate_name(self, value):
        return self._text(value, "Name", 1, 20)

    def validate_contact(self, value):
        ok, message = self._text(value, "Contact", 1, 30, required=False)
        if not ok:
            return ok, message
        text = self.clean(value)
        if text and not self.CONTACT_RE.fullmatch(text):
            return False, "Contact may only contain digits, letters, + - _ . @ ( ) and spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (maximum 30 characters)."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        text = self.clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-01-31)."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value):
        if not self.clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        text = self.clean(value)
        if not text:
            return False, "Stock quantity cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > self.MAX_STOCK:
            return False, f"Stock quantity is too large (maximum {self.MAX_STOCK})."
        return True, ""

    def validate_search_text(self, value):
        return self._text(value, "Search text", 1, 30, required=False)


validator = Validator()
