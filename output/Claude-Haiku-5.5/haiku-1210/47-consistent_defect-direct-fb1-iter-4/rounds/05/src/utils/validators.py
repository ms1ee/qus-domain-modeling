"""Input validation. Every validate_* method returns (is_valid, error_message)."""
import re
from datetime import datetime


def clean_text(value):
    """Return the value as a stripped string ('' for None)."""
    if value is None:
        return ""
    return str(value).strip()


def has_control_chars(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*")
    PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]*[0-9]")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_RE = re.compile(r"[0-9]+")
    MD5_RE = re.compile(r"[0-9a-f]{32}")

    @staticmethod
    def _length_check(text, label, min_len, max_len):
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len:
            return False, f"{label} must be at least {min_len} characters long."
        if len(text) > max_len:
            return False, f"{label} must not exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        ok, err = self._length_check(text, "Student ID", 1, 20)
        if not ok:
            return ok, err
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may contain only letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        ok, err = self._length_check(text, "Password", 6, 32)
        if not ok:
            return ok, err
        if has_control_chars(text):
            return False, "Password contains invalid control characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        ok, err = self._length_check(text, "Name", 1, 20)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(text):
            return False, "Name may contain only letters (English or Chinese), spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address."""
        text = clean_text(value)
        if not text:
            return True, ""
        ok, err = self._length_check(text, "Contact", 1, 30)
        if not ok:
            return ok, err
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_book_id(self, value):
        text = clean_text(value)
        ok, err = self._length_check(text, "Book ID", 1, 30)
        if not ok:
            return ok, err
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may contain only letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_book_name(self, value):
        text = clean_text(value)
        ok, err = self._length_check(text, "Book title", 1, 30)
        if not ok:
            return ok, err
        if has_control_chars(text):
            return False, "Book title contains invalid control characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        ok, err = self._length_check(text, "Author", 1, 20)
        if not ok:
            return ok, err
        if has_control_chars(text):
            return False, "Author contains invalid control characters."
        return True, ""

    def validate_category(self, value):
        """Optional category, 1-10 characters."""
        text = clean_text(value)
        if not text:
            return True, ""
        ok, err = self._length_check(text, "Category", 1, 10)
        if not ok:
            return ok, err
        if has_control_chars(text):
            return False, "Category contains invalid control characters."
        return True, ""

    def validate_publisher(self, value):
        """Optional publisher, 1-30 characters."""
        text = clean_text(value)
        if not text:
            return True, ""
        ok, err = self._length_check(text, "Publisher", 1, 30)
        if not ok:
            return ok, err
        if has_control_chars(text):
            return False, "Publisher contains invalid control characters."
        return True, ""

    def validate_date(self, value):
        """Required date in YYYY-MM-DD format that must be a real calendar date."""
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not clean_text(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not text:
            return False, "Quantity cannot be empty."
        if not self.INT_RE.fullmatch(text):
            return False, "Quantity must be a non-negative whole number."
        if int(text) > 1000000:
            return False, "Quantity is too large (maximum 1,000,000)."
        return True, ""

    def validate_search_text(self, value):
        """Optional search keyword, up to 30 characters."""
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Search text must not exceed 30 characters."
        if has_control_chars(text):
            return False, "Search text contains invalid control characters."
        return True, ""

    def to_int(self, value):
        return int(clean_text(value))

    def is_md5_hash(self, value):
        return isinstance(value, str) and self.MD5_RE.fullmatch(value) is not None


validator = Validator()
