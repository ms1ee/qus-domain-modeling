"""Input validation rules shared by the services and the command-line menus."""
import datetime
import re

BAD_CHARACTERS = set('<>"`\\|;*')
PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
_NAME_RE = re.compile(r"\w[\w .'\-]*")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_QUANTITY_RE = re.compile(r"\d{1,9}")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]{4,28}[0-9]")


class Validator:
    """Each validate_* method returns (bool valid, str error_message)."""

    @staticmethod
    def clean(value):
        """Return the value as a stripped string ("" for None)."""
        return "" if value is None else str(value).strip()

    def _check_text(self, value, field, max_len):
        text = self.clean(value)
        if not text:
            return False, f"{field} cannot be empty."
        if len(text) > max_len:
            return False, f"{field} cannot exceed {max_len} characters."
        if _CONTROL_RE.search(text) or any(ch in BAD_CHARACTERS for ch in text):
            return False, f"{field} contains illegal characters."
        return True, ""

    def validate_student_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not _STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if not raw or not raw.strip():
            return False, "Password cannot be empty."
        if len(raw) < PASSWORD_MIN_LENGTH:
            return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long."
        if len(raw) > PASSWORD_MAX_LENGTH:
            return False, f"Password cannot exceed {PASSWORD_MAX_LENGTH} characters."
        if _CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        text = self.clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not _NAME_RE.fullmatch(text):
            return False, "Name may contain letters, digits, spaces, dots, hyphens and apostrophes only."
        return True, ""

    def validate_contact(self, value):
        text = self.clean(value)
        if not text:
            return False, "Contact cannot be empty."
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if not (_EMAIL_RE.fullmatch(text) or _PHONE_RE.fullmatch(text)):
            return False, "Contact must be a valid phone number or email address."
        return True, ""

    def validate_book_id(self, value):
        text = self.clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not _BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30)

    def validate_date(self, value):
        text = self.clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not _DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_quantity(self, value):
        text = self.clean(value)
        if not _QUANTITY_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number."
        return True, ""


validator = Validator()
