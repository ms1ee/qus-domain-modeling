"""Input validation rules for user, book and circulation data."""
import re
from datetime import date, datetime

from config.settings import BUSINESS_RULES as RULES

_STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
_NAME_PATTERN = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
_TEL_PATTERN = re.compile(r"\+?[0-9A-Za-z .()\-@_]+")
_BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
_DATE_SEPARATED_PATTERN = re.compile(r"([0-9]{4})([-/])([0-9]{1,2})\2([0-9]{1,2})")
_DATE_COMPACT_PATTERN = re.compile(r"([0-9]{4})([0-9]{2})([0-9]{2})")
_STOCK_PATTERN = re.compile(r"[0-9]+")
MAX_STOCK = 1000000

DATE_FORMAT_HELP = "Invalid date format. Use YYYY-MM-DD (for example 2023-09-01)."


def clean_text(value):
    """Convert a value to a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def _has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    def _check_text(self, value, label, max_len, required=True):
        text = clean_text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} is too long (maximum {max_len} characters)."
        if _has_control_chars(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < RULES["student_id_min_len"]:
            return False, f"Student ID must be at least {RULES['student_id_min_len']} characters long."
        if len(text) > RULES["student_id_max_len"]:
            return False, f"Student ID is too long (maximum {RULES['student_id_max_len']} characters)."
        if not _STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > RULES["name_max_len"]:
            return False, f"Name is too long (maximum {RULES['name_max_len']} characters)."
        if not _NAME_PATTERN.fullmatch(text):
            return False, ("Name may only contain Chinese or English letters, spaces, dots, "
                           "apostrophes and hyphens.")
        return True, ""

    def validate_password(self, value):
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) < RULES["password_min_len"]:
            return False, f"Password is too short (minimum {RULES['password_min_len']} characters)."
        if len(text) > RULES["password_max_len"]:
            return False, f"Password is too long (maximum {RULES['password_max_len']} characters)."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > RULES["tel_max_len"]:
            return False, f"Contact is too long (maximum {RULES['tel_max_len']} characters)."
        if not _TEL_PATTERN.fullmatch(text):
            return False, "Contact may only contain digits, letters and phone/e-mail symbols."
        return True, ""

    def validate_book_id(self, value):
        ok, msg = self._check_text(value, "Book ID", RULES["book_id_max_len"])
        if not ok:
            return ok, msg
        if not _BOOK_ID_PATTERN.fullmatch(clean_text(value)):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Title", RULES["book_name_max_len"])

    def validate_author(self, value):
        return self._check_text(value, "Author", RULES["author_max_len"])

    def validate_category(self, value):
        return self._check_text(value, "Category", RULES["category_max_len"], required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", RULES["publisher_max_len"], required=False)

    def validate_date(self, value):
        """Validate a date. Accepts YYYY-MM-DD, YYYY/MM/DD or YYYYMMDD, and date/datetime objects.

        Every rejection message starts with 'Invalid date format'. The date must exist in
        the calendar (e.g. 2023-02-30 is rejected).
        """
        if isinstance(value, datetime):
            text = value.strftime("%Y-%m-%d")
        elif isinstance(value, date):
            text = value.isoformat()
        else:
            text = clean_text(value)
        if not text:
            return False, DATE_FORMAT_HELP
        match = _DATE_SEPARATED_PATTERN.fullmatch(text)
        if match:
            year, month, day = int(match.group(1)), int(match.group(3)), int(match.group(4))
        else:
            match = _DATE_COMPACT_PATTERN.fullmatch(text)
            if not match:
                return False, DATE_FORMAT_HELP
            year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
        if year < 1000:
            return False, "Invalid date format: the year is out of the supported range."
        try:
            date(year, month, day)
        except ValueError:
            return False, "Invalid date format: the date does not exist (check the month and day)."
        return True, ""

    def validate_optional_date(self, value):
        if isinstance(value, (date, datetime)):
            return self.validate_date(value)
        if clean_text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative integer."
        if isinstance(value, int):
            number = value
        else:
            text = clean_text(value)
            if text == "":
                return False, "Stock quantity cannot be empty."
            if not _STOCK_PATTERN.fullmatch(text):
                return False, "Stock quantity must be a non-negative integer."
            number = int(text)
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > MAX_STOCK:
            return False, f"Stock quantity is unreasonably large (maximum {MAX_STOCK})."
        return True, ""


validator = Validator()
