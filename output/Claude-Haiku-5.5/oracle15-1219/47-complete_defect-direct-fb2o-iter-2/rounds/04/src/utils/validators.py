"""Input validation rules shared by the services and the command-line interface."""
import re
from datetime import datetime

MIN_PASSWORD_LENGTH = 8
_NAME_EXTRA_CHARS = set(" .-'\u00b7")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_EMAIL_PATTERN = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
_PHONE_PATTERN = r"\+?[0-9][0-9\- ()]{4,28}[0-9]"


class Validator:
    @staticmethod
    def _str(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._str(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be 20 characters or fewer."
        if not re.fullmatch(r"[A-Za-z0-9]+", text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) > 64:
            return False, "Password must be 64 characters or fewer."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: use at least {MIN_PASSWORD_LENGTH} characters."
        if not re.search(r"[a-z]", text) or not re.search(r"[A-Z]", text) or not re.search(r"[0-9]", text):
            return False, "Password is too weak: it must contain uppercase letters, lowercase letters and digits."
        return True, ""

    def validate_name(self, value):
        text = self._str(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name must be 20 characters or fewer."
        if not all(ch.isalpha() or ch in _NAME_EXTRA_CHARS for ch in text):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, hyphens or apostrophes."
        return True, ""

    def validate_tel(self, value):
        text = self._str(value)
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact must be 30 characters or fewer."
        if re.fullmatch(_PHONE_PATTERN, text) or re.fullmatch(_EMAIL_PATTERN, text):
            return True, ""
        return False, "Contact must be a phone number or an email address."

    def validate_book_id(self, value):
        text = self._str(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 30 characters or fewer."
        if not re.fullmatch(r"[A-Za-z0-9\-]+", text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        text = self._str(value)
        if not text:
            return False, "Book title cannot be empty."
        if len(text) > 30:
            return False, "Book title must be 30 characters or fewer."
        if _CONTROL_CHARS.search(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = self._str(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author must be 20 characters or fewer."
        if _CONTROL_CHARS.search(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        text = self._str(value)
        if not text:
            return False, "Category cannot be empty."
        if len(text) > 10:
            return False, "Category must be 10 characters or fewer."
        return True, ""

    def validate_publisher(self, value):
        text = self._str(value)
        if not text:
            return False, "Publisher cannot be empty."
        if len(text) > 30:
            return False, "Publisher must be 30 characters or fewer."
        return True, ""

    def validate_date(self, value):
        text = self._str(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "This date does not exist. Use a valid YYYY-MM-DD date."
        return True, ""

    def validate_stock(self, value):
        text = self._str(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > 100000:
            return False, "Stock quantity is too large (maximum 100000)."
        return True, ""

    def validate_search_term(self, value):
        text = self._str(value)
        if not text:
            return False, "Search keyword cannot be empty."
        if len(text) > 50:
            return False, "Search keyword must be 50 characters or fewer."
        if _CONTROL_CHARS.search(text):
            return False, "Search keyword contains invalid characters."
        return True, ""

    def validate_file_path(self, value):
        text = self._str(value)
        if not text:
            return False, "File path cannot be empty."
        if len(text) > 260:
            return False, "File path is too long."
        return True, ""


validator = Validator()
