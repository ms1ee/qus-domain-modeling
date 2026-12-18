"""Input validation rules for users, books and circulation data."""
import re
from datetime import date, datetime

STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
BOOK_ID_RE = re.compile(r"[A-Za-z0-9_\-]+")
NAME_RE = re.compile(r"\w[\w .\-']*")
PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]{4,28}")
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
QUANTITY_RE = re.compile(r"[0-9]{1,9}")
CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
UPPER_RE = re.compile(r"[A-Z]")
LOWER_RE = re.compile(r"[a-z]")
DIGIT_RE = re.compile(r"[0-9]")
SPECIAL_RE = re.compile(r"[^A-Za-z0-9]")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 64


def clean_text(value):
    """Strip a value; return None when it is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class Validator:
    """Validation helpers. Each validate_* method returns (is_valid, error_message)."""

    @staticmethod
    def _check_text(value, field, min_len, max_len, required=True):
        text = "" if value is None else str(value).strip()
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len:
            return False, f"{field} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters."
        if CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        ok, msg = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not STUDENT_ID_RE.fullmatch(str(value).strip()):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Password strength: non-empty, 8-64 characters, with an uppercase letter,
        a lowercase letter, a digit and a special character."""
        if value is None:
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters long."
        if len(text) > MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {MAX_PASSWORD_LENGTH} characters."
        if CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if not (UPPER_RE.search(text) and LOWER_RE.search(text)):
            return False, "Password is too weak: it must contain both uppercase and lowercase letters."
        if not DIGIT_RE.search(text):
            return False, "Password is too weak: it must contain at least one digit."
        if not SPECIAL_RE.search(text):
            return False, "Password is too weak: it must contain at least one special character."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not NAME_RE.fullmatch(str(value).strip()):
            return False, "Name may contain letters (including Chinese), digits, spaces, '.', '-' and apostrophes only."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address."""
        ok, msg = self._check_text(value, "Contact", 1, 30, required=False)
        if not ok or clean_text(value) is None:
            return ok, msg
        text = str(value).strip()
        if PHONE_RE.fullmatch(text) or EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not BOOK_ID_RE.fullmatch(str(value).strip()):
            return False, "Book ID may only contain letters, digits, '-' and '_'."
        return True, ""

    def validate_author(self, value):
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        """Invalid date format: date must be strict YYYY-MM-DD and a real calendar date."""
        if value is None:
            text = ""
        elif isinstance(value, (date, datetime)):
            text = value.strftime("%Y-%m-%d")
        else:
            text = str(value).strip()
        if not text:
            return False, "Invalid date: cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: the date does not exist in the calendar."
        return True, ""

    def validate_optional_date(self, value):
        if clean_text(value) is None:
            return True, ""
        return self.validate_date(value)

    def validate_quantity(self, value):
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Quantity cannot be empty."
        if not QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""

    def validate_role(self, value):
        text = "" if value is None else str(value).strip()
        if text not in ("0", "1"):
            return False, "Enter 0 (regular user) or 1 (administrator)."
        return True, ""


validator = Validator()
