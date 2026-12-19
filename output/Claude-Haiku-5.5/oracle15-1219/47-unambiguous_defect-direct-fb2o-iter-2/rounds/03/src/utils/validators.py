"""Input validation rules for user and book data."""
import re
import datetime as _dt


class Validator:
    MIN_STUDENT_ID_LEN = 4
    MAX_STUDENT_ID_LEN = 10
    MIN_PASSWORD_LEN = 6
    MAX_PASSWORD_LEN = 20
    FORBIDDEN_CHARS = set('<>{}[]\\;`"')
    PHONE_PATTERN = r"\+?\d[\d\- ()]{4,28}"
    EMAIL_PATTERN = r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+"

    def _is_empty(self, value):
        return value is None or str(value).strip() == ""

    def validate_student_id(self, value):
        if self._is_empty(value):
            return False, "Student ID cannot be empty."
        v = str(value).strip()
        if len(v) < self.MIN_STUDENT_ID_LEN:
            return False, f"Student ID must be at least {self.MIN_STUDENT_ID_LEN} characters."
        if len(v) > self.MAX_STUDENT_ID_LEN:
            return False, f"Student ID must not exceed {self.MAX_STUDENT_ID_LEN} characters."
        if not re.fullmatch(r"[A-Za-z0-9]+", v):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        v = str(value)
        if len(v) < self.MIN_PASSWORD_LEN:
            return False, f"Password must be at least {self.MIN_PASSWORD_LEN} characters long."
        if len(v) > self.MAX_PASSWORD_LEN:
            return False, f"Password must not exceed {self.MAX_PASSWORD_LEN} characters."
        if any(ch.isspace() for ch in v):
            return False, "Password must not contain spaces."
        return True, ""

    def validate_name(self, value):
        if self._is_empty(value):
            return False, "Name cannot be empty."
        v = str(value).strip()
        if len(v) > 20:
            return False, "Name must not exceed 20 characters."
        if not re.fullmatch(r"[\w .'\-]+", v):
            return False, "Name may only contain letters (Chinese or English), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        if self._is_empty(value):
            return True, ""
        v = str(value).strip()
        if len(v) > 30:
            return False, "Contact information must not exceed 30 characters."
        if re.fullmatch(self.PHONE_PATTERN, v) or re.fullmatch(self.EMAIL_PATTERN, v):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def _validate_text(self, value, label, max_len, required):
        if self._is_empty(value):
            return (False, f"{label} cannot be empty.") if required else (True, "")
        v = str(value).strip()
        if len(v) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        if any(ch in self.FORBIDDEN_CHARS or ord(ch) < 32 for ch in v):
            return False, f"{label} contains illegal characters."
        return True, ""

    def validate_book_title(self, value):
        return self._validate_text(value, "Book title", 30, True)

    def validate_author(self, value):
        return self._validate_text(value, "Author", 20, True)

    def validate_category(self, value):
        return self._validate_text(value, "Category", 10, False)

    def validate_publisher(self, value):
        return self._validate_text(value, "Publisher", 30, False)

    def validate_book_id(self, value):
        """Book IDs: 1-30 characters; letters, digits, hyphens, underscores and dots (ISBN recommended)."""
        if self._is_empty(value):
            return False, "Book ID cannot be empty."
        v = str(value).strip()
        if len(v) > 30:
            return False, "Book ID must not exceed 30 characters."
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+", v):
            return False, "Book ID may only contain letters, digits, hyphens, underscores and dots (ISBN recommended)."
        return True, ""

    def validate_date(self, value):
        """Validate a date. Accepts date/datetime objects or strings parsed in the YYYY-MM-DD format."""
        if isinstance(value, (_dt.date, _dt.datetime)):
            return True, ""
        if self._is_empty(value):
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        v = str(value).strip()
        if not re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", v):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2023-09-01)."
        try:
            _dt.datetime.strptime(v, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: the date does not exist in the calendar."
        return True, ""

    def validate_non_negative_int(self, value):
        if self._is_empty(value):
            return False, "Quantity cannot be empty."
        v = str(value).strip()
        if not re.fullmatch(r"\d+", v):
            return False, "Quantity must be a non-negative whole number."
        if int(v) > 1000000:
            return False, "Quantity is unreasonably large."
        return True, ""


validator = Validator()
