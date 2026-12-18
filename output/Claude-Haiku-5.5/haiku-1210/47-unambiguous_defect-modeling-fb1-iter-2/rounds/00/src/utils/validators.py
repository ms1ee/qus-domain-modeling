"""Input validation rules for user, book, date and other user-entered data."""
import re
from datetime import datetime
from typing import Optional, Tuple

from config.settings import MAX_STOCK


class Validator:
    """Every validation method returns (is_valid, error_message)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*")
    TEL_RE = re.compile(r"(\+?\d[\d \-()]{4,28}\d)|([A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    STOCK_RE = re.compile(r"\d+")

    @staticmethod
    def _check_length(value, label: str, min_len: int, max_len: int) -> Tuple[bool, str]:
        if not isinstance(value, str):
            return False, f"{label} must be text."
        if value.strip() == "":
            return False, f"{label} cannot be empty."
        if len(value) < min_len:
            return False, f"{label} must be at least {min_len} characters."
        if len(value) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            return False, f"{label} contains illegal control characters."
        return True, ""

    @staticmethod
    def _match(pattern, value: str, message: str) -> Tuple[bool, str]:
        if pattern.fullmatch(value):
            return True, ""
        return False, message

    def validate_student_id(self, value) -> Tuple[bool, str]:
        ok, msg = self._check_length(value, "Student ID", 4, 10)
        if not ok:
            return ok, msg
        return self._match(self.STUDENT_ID_RE, value, "Student ID may only contain letters and digits.")

    def validate_password(self, value) -> Tuple[bool, str]:
        if not isinstance(value, str) or value == "":
            return False, "Password cannot be empty."
        if len(value) < 6:
            return False, "Password is too short (minimum 6 characters)."
        if len(value) > 20:
            return False, "Password is too long (maximum 20 characters)."
        if any(ch.isspace() for ch in value):
            return False, "Password cannot contain whitespace."
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value) -> Tuple[bool, str]:
        ok, msg = self._check_length(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        return self._match(self.NAME_RE, value,
                           "Name may only contain letters (Chinese or English), spaces, dots, hyphens and apostrophes.")

    def validate_tel(self, value) -> Tuple[bool, str]:
        ok, msg = self._check_length(value, "Contact", 1, 30)
        if not ok:
            return ok, msg
        return self._match(self.TEL_RE, value,
                           "Contact must be a phone number (digits, spaces, + - ( )) or an email address.")

    def validate_book_id(self, value) -> Tuple[bool, str]:
        ok, msg = self._check_length(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        return self._match(self.BOOK_ID_RE, value, "Book ID may only contain letters, digits and hyphens.")

    def validate_book_name(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Book title", 1, 30)

    def validate_author(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Author", 1, 20)

    def validate_category(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Category", 1, 10)

    def validate_publisher(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Publisher", 1, 30)

    def validate_search_term(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Search term", 1, 50)

    def validate_path(self, value) -> Tuple[bool, str]:
        return self._check_length(value, "Path", 1, 255)

    def validate_date(self, value) -> Tuple[bool, str]:
        if not isinstance(value, str) or value.strip() == "":
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        text = value.strip()
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must be in YYYY-MM-DD format."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def parse_stock(self, value) -> Optional[int]:
        """Return the stock as an int if valid (0..MAX_STOCK), otherwise None."""
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            number = value
        else:
            text = str(value).strip() if value is not None else ""
            if not self.STOCK_RE.fullmatch(text):
                return None
            number = int(text)
        if number < 0 or number > MAX_STOCK:
            return None
        return number

    def validate_stock(self, value) -> Tuple[bool, str]:
        if self.parse_stock(value) is None:
            return False, f"Stock quantity must be a whole number between 0 and {MAX_STOCK}."
        return True, ""


validator = Validator()
