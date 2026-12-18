"""Input validation rules for user-entered data."""
import re
from datetime import datetime

FORBIDDEN_TEXT_CHARS = set("<>;'\"\\`")

STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{3,20}")
NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z ]{1,20}")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
TEL_RE = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
STOCK_RE = re.compile(r"\d{1,7}")


class Validator:
    """Validates user input and returns (bool valid, str error message)."""

    def _text(self, value, label, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > 200:
            return False, f"{label} is far too long."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, f"{label} contains control characters."
        if any(ch in FORBIDDEN_TEXT_CHARS for ch in text):
            return False, f"{label} contains illegal characters (< > ; ' \" \\ `)."
        if len(text) < min_len:
            return False, f"{label} is too short (min {min_len} characters)."
        if len(text) > max_len:
            return False, f"{label} is too long (max {max_len} characters)."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < 3:
            return False, "Student ID is too short (min 3 characters)."
        if len(text) > 20:
            return False, "Student ID is too long (max 20 characters)."
        if not STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw:
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password is too short (min 6 characters)."
        if len(raw) > 32:
            return False, "Password is too long (max 32 characters)."
        if any(ch.isspace() for ch in raw):
            return False, "Password cannot contain spaces."
        return True, ""

    def validate_name(self, value):
        ok, err = self._text(value, "Name", 1, 20)
        if not ok:
            return ok, err
        if not NAME_RE.fullmatch(str(value).strip()):
            return False, "Name may only contain Chinese characters, English letters and spaces."
        return True, ""

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information is too long (max 30 characters)."
        if TEL_RE.fullmatch(text) or EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (max 30 characters)."
        if not BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._text(value, "Publisher", 1, 30, required=False)

    def validate_search_term(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Search term is too long (max 30 characters)."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
            return False, "Search term contains control characters."
        return True, ""

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = "0" if value is None else str(value).strip()
        if not text:
            return False, "Stock quantity cannot be empty."
        if not STOCK_RE.fullmatch(text):
            return False, "Stock quantity must be a non-negative integer."
        return True, ""


validator = Validator()
