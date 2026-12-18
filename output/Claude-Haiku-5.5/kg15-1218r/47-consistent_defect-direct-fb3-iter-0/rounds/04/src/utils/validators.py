"""Input validation helpers shared by the CLI and the service layer."""
import re
from datetime import date, datetime

NAME_PATTERN = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
TEL_PATTERN = re.compile(r"[A-Za-z0-9@.+\-\s()]+")
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MD5_PATTERN = re.compile(r"[0-9a-f]{32}")
CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


def is_md5_hash(value):
    """Return True if value looks like a 32-character lowercase MD5 hash."""
    return bool(MD5_PATTERN.fullmatch(str(value or "")))


def parse_non_negative_int(value):
    """Convert value to a non-negative int, or return None if impossible."""
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


class Validator:
    """Validation rules. Every method returns (bool valid, str error_message)."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def validate_text(self, value, field, max_len, min_len=1, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{field} must be {min_len}-{max_len} characters long."
        if CONTROL_PATTERN.search(text):
            return False, f"{field} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if not text.strip():
            return False, "Password cannot be empty."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        ok, message = self.validate_text(value, "Name", 20)
        if not ok:
            return ok, message
        if not NAME_PATTERN.fullmatch(self._clean(value)):
            return False, ("Name may only contain Chinese characters, letters, spaces, "
                           "dots, apostrophes and hyphens.")
        return True, ""

    def validate_tel(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if not TEL_PATTERN.fullmatch(text):
            return False, "Contact information may only contain a phone number or e-mail address."
        return True, ""

    def validate_date(self, value):
        """Validate a YYYY-MM-DD date (date/datetime objects are accepted as already valid)."""
        if isinstance(value, date):
            return True, ""
        raw = "" if value is None else str(value)
        if not raw.strip():
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not DATE_PATTERN.fullmatch(raw):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(raw, "%Y-%m-%d")
        except ValueError:
            return False, "This date does not exist. Please check the month and day."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 30, required=False)

    def validate_non_negative_int(self, value):
        text = self._clean(value)
        if not text:
            return False, "Quantity cannot be empty."
        if parse_non_negative_int(text) is None:
            return False, "Quantity must be a non-negative whole number."
        return True, ""

    def validate_file_path(self, value):
        text = self._clean(value)
        if not text:
            return False, "File path cannot be empty."
        if len(text) > 260:
            return False, "File path is too long."
        if CONTROL_PATTERN.search(text):
            return False, "File path contains invalid characters."
        return True, ""


validator = Validator()
