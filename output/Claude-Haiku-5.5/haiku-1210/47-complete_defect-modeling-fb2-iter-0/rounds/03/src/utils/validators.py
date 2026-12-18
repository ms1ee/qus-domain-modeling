"""Input validation rules for users, books, dates and generic text."""

import datetime
import re


class Validator:
    STUDENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9]+$")
    NAME_PATTERN = re.compile(r"^[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .'\-]*$")
    PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9 \-()]{4,28}[0-9]$")
    EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
    BOOK_ID_PATTERN = re.compile(r"^[A-Za-z0-9\-]+$")
    DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    CONTROL_PATTERN = re.compile(r"[\x00-\x1f\x7f]")
    INT_PATTERN = re.compile(r"^\d+$", re.ASCII)
    UPPER_PATTERN = re.compile(r"[A-Z]")
    LOWER_PATTERN = re.compile(r"[a-z]")
    DIGIT_PATTERN = re.compile(r"[0-9]")
    SPECIAL_PATTERN = re.compile(r"[^A-Za-z0-9]")

    def _check_text(self, value, label: str, min_len: int, max_len: int) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} character(s)."
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self.CONTROL_PATTERN.search(text):
            return False, f"{label} contains illegal characters."
        return True, ""

    def _check_optional_text(self, value, label: str, max_len: int) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self._check_text(text, label, 1, max_len)

    def validate_student_id(self, value) -> tuple[bool, str]:
        ok, msg = self._check_text(value, "Student ID", 1, 20)
        if not ok:
            return ok, msg
        if not self.STUDENT_ID_PATTERN.match(str(value).strip()):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_name(self, value) -> tuple[bool, str]:
        ok, msg = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_PATTERN.match(str(value).strip()):
            return False, "Name may only contain Chinese or English letters, spaces, dots, hyphens and apostrophes."
        return True, ""

    def validate_password(self, value) -> tuple[bool, str]:
        if value is None or str(value) == "":
            return False, "Password cannot be empty."
        text = str(value)
        if not text.strip():
            return False, "Password cannot consist only of spaces."
        if len(text) < 8:
            return False, "Password must be at least 8 characters."
        if len(text) > 64:
            return False, "Password must be at most 64 characters."
        if self.CONTROL_PATTERN.search(text):
            return False, "Password contains illegal characters."
        if not self.UPPER_PATTERN.search(text):
            return False, "Password must contain an uppercase letter."
        if not self.LOWER_PATTERN.search(text):
            return False, "Password must contain a lowercase letter."
        if not self.DIGIT_PATTERN.search(text):
            return False, "Password must contain a digit."
        if not self.SPECIAL_PATTERN.search(text):
            return False, "Password must contain a special character."
        return True, ""

    def validate_tel(self, value) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact must be at most 30 characters."
        if self.PHONE_PATTERN.match(text) or self.EMAIL_PATTERN.match(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_date(self, value) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_PATTERN.match(text):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return True, ""
        return self.validate_date(text)

    def validate_book_id(self, value) -> tuple[bool, str]:
        ok, msg = self._check_text(value, "Book ID", 1, 30)
        if not ok:
            return ok, msg
        if not self.BOOK_ID_PATTERN.match(str(value).strip()):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_name(self, value) -> tuple[bool, str]:
        return self._check_text(value, "Title", 1, 30)

    def validate_author(self, value) -> tuple[bool, str]:
        return self._check_text(value, "Author", 1, 20)

    def validate_category(self, value) -> tuple[bool, str]:
        return self._check_optional_text(value, "Category", 10)

    def validate_publisher(self, value) -> tuple[bool, str]:
        return self._check_optional_text(value, "Publisher", 30)

    def validate_non_negative_int(self, value) -> tuple[bool, str]:
        text = "" if value is None else str(value).strip()
        if not text:
            return False, "Quantity cannot be empty."
        if not self.INT_PATTERN.match(text):
            return False, "Quantity must be a non-negative integer."
        if int(text) > 1_000_000:
            return False, "Quantity must not exceed 1000000."
        return True, ""


validator = Validator()
