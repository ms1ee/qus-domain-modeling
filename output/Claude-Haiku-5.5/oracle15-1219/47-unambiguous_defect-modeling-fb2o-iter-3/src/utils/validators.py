"""Input validation helpers used by the CLI and the service layer.

Every validation method returns a tuple (is_valid, error_message); the error
message is an empty string when the value is valid.
"""

import re
from datetime import datetime
from typing import Tuple

Result = Tuple[bool, str]


class Validator:
    """Validation rules for users, books, dates and quantities."""

    STUDENT_ID_RE = re.compile(r"^[A-Za-z0-9]+$")
    BOOK_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_.]*$")
    NAME_RE = re.compile(r"^\w[\w\s.\-']*$")
    PHONE_RE = re.compile(r"^\+?[0-9][0-9\-\s()]{4,28}$")
    EMAIL_RE = re.compile(r"^[\w.+\-]+@[\w\-]+(\.[\w\-]+)+$")
    DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    STUDENT_ID_MIN = 4
    STUDENT_ID_MAX = 20
    PASSWORD_MIN = 6
    PASSWORD_MAX = 20
    NAME_MAX = 20
    BOOK_ID_MAX = 30
    TITLE_MAX = 30
    AUTHOR_MAX = 20
    CATEGORY_MAX = 10
    PUBLISHER_MAX = 30
    TEL_MAX = 30
    MAX_QUANTITY = 1000000

    @staticmethod
    def _clean(value) -> str:
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value) -> Result:
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) < self.STUDENT_ID_MIN:
            return False, f"Student ID must be at least {self.STUDENT_ID_MIN} characters."
        if len(text) > self.STUDENT_ID_MAX:
            return False, f"Student ID must not exceed {self.STUDENT_ID_MAX} characters."
        if not self.STUDENT_ID_RE.match(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value) -> Result:
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if text.strip() == "":
            return False, "Password cannot consist only of spaces."
        if len(text) < self.PASSWORD_MIN:
            return False, f"Password must be at least {self.PASSWORD_MIN} characters."
        if len(text) > self.PASSWORD_MAX:
            return False, f"Password must not exceed {self.PASSWORD_MAX} characters."
        if self.CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value) -> Result:
        text = self._clean(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > self.NAME_MAX:
            return False, f"Name must be 1-{self.NAME_MAX} characters."
        if self.CONTROL_RE.search(text) or not self.NAME_RE.match(text):
            return False, "Name may only contain letters, digits, spaces, '.', '-' or apostrophes."
        return True, ""

    def validate_text(self, value, field, max_length, allow_empty=False) -> Result:
        text = self._clean(value)
        if not text:
            if allow_empty:
                return True, ""
            return False, f"{field} cannot be empty."
        if len(text) > max_length:
            return False, f"{field} must not exceed {max_length} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{field} contains illegal control characters."
        return True, ""

    def validate_book_id(self, value) -> Result:
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > self.BOOK_ID_MAX:
            return False, f"Book ID must not exceed {self.BOOK_ID_MAX} characters."
        if not self.BOOK_ID_RE.match(text):
            return False, "Book ID may only contain letters, digits, '-', '_' or '.'."
        return True, ""

    def validate_book_name(self, value) -> Result:
        return self.validate_text(value, "Book title", self.TITLE_MAX)

    def validate_author(self, value) -> Result:
        return self.validate_text(value, "Author", self.AUTHOR_MAX)

    def validate_category(self, value) -> Result:
        return self.validate_text(value, "Category", self.CATEGORY_MAX, allow_empty=True)

    def validate_publisher(self, value) -> Result:
        return self.validate_text(value, "Publisher", self.PUBLISHER_MAX, allow_empty=True)

    def validate_tel(self, value) -> Result:
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > self.TEL_MAX:
            return False, f"Contact must not exceed {self.TEL_MAX} characters."
        if self.PHONE_RE.match(text) or self.EMAIL_RE.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value, allow_empty=False) -> Result:
        text = self._clean(value)
        if not text:
            if allow_empty:
                return True, ""
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.match(text):
            return False, "Invalid date format. Use the format YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date: this calendar date does not exist."
        return True, ""

    def validate_optional_date(self, value) -> Result:
        return self.validate_date(value, allow_empty=True)

    def validate_non_negative_int(self, value, field="Quantity") -> Result:
        text = self._clean(value)
        if not text:
            return False, f"{field} cannot be empty."
        try:
            number = int(text)
        except ValueError:
            return False, f"{field} must be a whole number."
        if number < 0:
            return False, f"{field} cannot be negative."
        if number > self.MAX_QUANTITY:
            return False, f"{field} is too large (maximum {self.MAX_QUANTITY})."
        return True, ""

    def validate_admin_flag(self, value) -> Result:
        if self._clean(value) in ("0", "1"):
            return True, ""
        return False, "Role must be 0 (regular user) or 1 (administrator)."


validator = Validator()
