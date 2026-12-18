"""Input validation rules for user-entered data."""
import re
from datetime import datetime

FORBIDDEN_CHARACTERS = set('<>{}[]|\\;"`$^~')
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ()]{4,29}")
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
STOCK_PATTERN = re.compile(r"\d+")
MAX_STOCK = 1000000


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    def _check_text(self, value, label, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if _has_control_chars(text):
            return False, f"{label} contains illegal control characters."
        if any(ch in FORBIDDEN_CHARACTERS for ch in text):
            return False, f"{label} contains special symbols that are not allowed."
        return True, ""

    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if not text.strip():
            return False, "Password cannot consist only of spaces."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if _has_control_chars(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        return self._check_text(value, "Name", 20)

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if PHONE_PATTERN.fullmatch(text) or EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = "" if value is None else str(value).strip()
        if not DATE_PATTERN.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = "" if value is None else str(value).strip()
        if not STOCK_PATTERN.fullmatch(text):
            return False, "Stock quantity must be a non-negative whole number."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity must not exceed {MAX_STOCK}."
        return True, ""

    def validate_keyword(self, value):
        return self._check_text(value, "Search keyword", 30)

    def validate_role(self, value):
        text = "" if value is None else str(value).strip()
        if text in ("0", "1"):
            return True, ""
        return False, "Enter 1 for administrator or 0 for regular user."

    def validate_file_path(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "File path cannot be empty."
        if len(text) > 260:
            return False, "File path is too long."
        if _has_control_chars(text):
            return False, "File path contains illegal control characters."
        return True, ""


validator = Validator()
