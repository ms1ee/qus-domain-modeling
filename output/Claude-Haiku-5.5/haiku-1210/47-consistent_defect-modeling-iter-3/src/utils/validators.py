"""Input validation rules for user input and stored data."""
import re
from datetime import datetime

FORBIDDEN_SYMBOLS = set("<>{}|\\^`;")
CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
NAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
TEL_PATTERN = re.compile(r"^\+?[0-9][0-9\- ()]*[0-9]$")
EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STOCK_PATTERN = re.compile(r"^\d{1,6}$")


def clean_text(value):
    """Return the stripped text, or None when the value is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


class Validator:
    def _check_text(self, value, label, min_len, max_len):
        text = clean_text(value)
        if text is None:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters (you entered {len(text)})."
        if CONTROL_CHAR_PATTERN.search(text):
            return False, f"{label} contains invalid control characters."
        bad = next((ch for ch in text if ch in FORBIDDEN_SYMBOLS), None)
        if bad is not None:
            return False, f"{label} contains an illegal symbol: '{bad}'."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if text is None:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not STUDENT_ID_PATTERN.match(text):
            return False, "Student ID may contain only letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < 6:
            return False, "Password must be at least 6 characters."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, err
        if not NAME_PATTERN.match(clean_text(value)):
            return False, "Name may contain only Chinese characters, English letters, spaces, dots, apostrophes or hyphens."
        return True, ""

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not BOOK_ID_PATTERN.match(clean_text(value)):
            return False, "Book ID may contain only letters, digits and hyphens (ISBN style recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30)

    def validate_tel(self, value):
        ok, err = self._check_text(value, "Contact", 1, 30)
        if not ok:
            return ok, err
        text = clean_text(value)
        if TEL_PATTERN.match(text) or EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_date(self, value):
        text = clean_text(value)
        if text is None:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_PATTERN.match(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"'{text}' is not a valid calendar date."
        return True, ""

    def validate_stock(self, value):
        text = clean_text(value)
        if text is None:
            return False, "Stock quantity cannot be empty."
        if not STOCK_PATTERN.match(text):
            return False, "Stock quantity must be a non-negative whole number (up to 6 digits)."
        return True, ""

    def validate_admin_flag(self, value):
        if clean_text(value) in ("0", "1"):
            return True, ""
        return False, "Enter 1 for Administrator or 0 for Regular user."


validator = Validator()
