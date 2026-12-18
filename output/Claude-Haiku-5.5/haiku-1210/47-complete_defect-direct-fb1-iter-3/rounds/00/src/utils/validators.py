"""Input validation rules for user and book data."""
import datetime
import re


class Validator:
    """Validation helpers. Each validate_* method returns (bool valid, str error)."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    DIGITS_RE = re.compile(r"[0-9]+")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
    MAX_STOCK = 1000000
    MAX_PASSWORD_LENGTH = 64

    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) > max_len:
            return False, f"{label} must be at most {max_len} characters."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no spaces or special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) > self.MAX_PASSWORD_LENGTH:
            return False, f"Password must be at most {self.MAX_PASSWORD_LENGTH} characters."
        if self.CONTROL_RE.search(raw):
            return False, "Password contains illegal control characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 20)
        if not ok:
            return ok, err
        if not self.NAME_RE.fullmatch(self._text(value)):
            return False, "Name may only contain Chinese or English letters, spaces, dots, apostrophes and hyphens."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, err
        if not self.BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        text = self._text(value)
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format (e.g. 2023-09-01)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_publish_time(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_stock(self, value):
        if isinstance(value, bool):
            return False, "Stock quantity must be a non-negative whole number."
        if isinstance(value, int):
            number = value
        else:
            text = self._text(value)
            if not self.DIGITS_RE.fullmatch(text):
                return False, "Stock quantity must be a non-negative whole number."
            number = int(text)
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > self.MAX_STOCK:
            return False, f"Stock quantity cannot exceed {self.MAX_STOCK}."
        return True, ""


validator = Validator()
