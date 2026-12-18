"""Input validation rules. Every validator returns a (is_valid, error_message) tuple."""

import re
from datetime import datetime

CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
FORBIDDEN_TEXT_RE = re.compile(r"[<>{}\[\]\\;|`]")
STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
NAME_RE = re.compile(r"^[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*$")
BOOK_ID_RE = re.compile(r"^[A-Za-z0-9\-]+$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\- ]{4,28}[0-9]$")
EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
STOCK_RE = re.compile(r"^\d{1,6}$")
LETTER_RE = re.compile(r"[A-Za-z]")
DIGIT_RE = re.compile(r"[0-9]")

MIN_PASSWORD_LENGTH = 6
MAX_PASSWORD_LENGTH = 1024  # sanity cap only; passwords are stored as MD5 hashes


def parse_non_negative_int(value):
    """Return the value as a non-negative int, or None if it is not one."""
    text = "" if value is None else str(value).strip()
    if not STOCK_RE.match(text):
        return None
    return int(text)


class Validator:
    """Format and business-rule validation for user input."""

    # ---- generic helpers ----
    def _check_text(self, value, label, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} is too long (max {max_len} characters)."
        if CONTROL_CHARS_RE.search(text) or FORBIDDEN_TEXT_RE.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    # ---- user data ----
    def validate_student_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID is too long (max 20 characters)."
        if not STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 20)
        if not ok:
            return ok, err
        if not NAME_RE.match(str(value).strip()):
            return False, "Name may only contain Chinese characters, letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_password(self, value):
        """Password strength: non-empty, at least 6 characters, containing a letter and a digit."""
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot consist only of spaces."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters long."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password is too long (max {MAX_PASSWORD_LENGTH} characters)."
        if not LETTER_RE.search(text) or not DIGIT_RE.search(text):
            return False, "Password is too weak: it must contain at least one letter and one digit."
        return True, ""

    def validate_tel(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information is too long (max 30 characters)."
        if PHONE_RE.match(text) or EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_role(self, value):
        if str(value).strip() in ("0", "1"):
            return True, ""
        return False, "Role must be 1 (Administrator) or 0 (Regular User)."

    # ---- book data ----
    def validate_book_id(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID is too long (max 30 characters)."
        if not BOOK_ID_RE.match(text):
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
        if not DATE_RE.match(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_optional_date(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_stock(self, value):
        if parse_non_negative_int(value) is None:
            return False, "Stock quantity must be a non-negative integer (0-999999)."
        return True, ""

    def validate_inventory(self, available, reserved, stock):
        """Check available <= stock and reserved <= stock (all non-negative)."""
        if available < 0 or reserved < 0 or stock < 0:
            return False, "Inventory values cannot be negative."
        if available > stock:
            return False, "Available quantity cannot exceed stock quantity."
        if reserved > stock:
            return False, "Reservation quantity cannot exceed stock quantity."
        return True, ""


validator = Validator()
