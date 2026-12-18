"""Input validation. Every validate_* method returns (is_valid: bool, error_message: str)."""
import datetime
import re

_STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
_NAME_RE = re.compile(r"[A-Za-z\u4e00-\u9fa5][A-Za-z\u4e00-\u9fa5 .'\-]*")
_TEL_RE = re.compile(r"[0-9+()\- ]{1,30}")
_EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(\.[\w\-]+)+")
_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-_.]{1,30}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
MAX_STOCK = 100000


class Validator:
    @staticmethod
    def _text(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, max_len, required=True):
        text = self._text(value)
        if not text:
            return (False, f"{label} cannot be empty.") if required else (True, "")
        if _CONTROL_RE.search(text):
            return False, f"{label} contains illegal control characters."
        if len(text) > max_len:
            return False, f"{label} cannot exceed {max_len} characters."
        return True, ""

    def validate_student_id(self, value):
        ok, err = self._check_text(value, "Student ID", 20)
        if not ok:
            return ok, err
        if not _STUDENT_ID_RE.fullmatch(self._text(value)):
            return False, "Student ID may only contain letters and digits."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if _CONTROL_RE.search(text):
            return False, "Password contains illegal control characters."
        if len(text) < 6:
            return False, "Password must be at least 6 characters long."
        if len(text) > 40:
            return False, "Password cannot exceed 40 characters."
        return True, ""

    def validate_name(self, value):
        ok, err = self._check_text(value, "Name", 20)
        if not ok:
            return ok, err
        if not _NAME_RE.fullmatch(self._text(value)):
            return False, "Name may only contain letters, Chinese characters, spaces, '.', ''' and '-'."
        return True, ""

    def validate_tel(self, value):
        text = self._text(value)
        if text == "":
            return True, ""
        if len(text) > 30:
            return False, "Contact cannot exceed 30 characters."
        if _TEL_RE.fullmatch(text) or _EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number or an e-mail address."

    def validate_date(self, value):
        text = self._text(value)
        if not _DATE_RE.fullmatch(text):
            return False, "Date must use the format YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if self._text(value) == "":
            return True, ""
        return self.validate_date(value)

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_book_id(self, value):
        ok, err = self._check_text(value, "Book ID", 30)
        if not ok:
            return ok, err
        if not _BOOK_ID_RE.fullmatch(self._text(value)):
            return False, "Book ID may only contain letters, digits, '-', '_' and '.'."
        return True, ""

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_stock(self, value):
        text = self._text(value)
        if text == "":
            return False, "Stock quantity cannot be empty."
        if not text.isdigit():
            return False, "Stock quantity must be a non-negative integer."
        if int(text) > MAX_STOCK:
            return False, f"Stock quantity cannot exceed {MAX_STOCK}."
        return True, ""


validator = Validator()
