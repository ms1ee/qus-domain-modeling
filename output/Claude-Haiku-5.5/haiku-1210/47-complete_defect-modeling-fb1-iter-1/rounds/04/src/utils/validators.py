"""Input validation. Every validator returns (is_valid, error_message)."""
import re
from datetime import datetime

MAX_INPUT_LENGTH = 200
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


class Validator:
    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]{1,20}")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z\u00b7.\- ]{1,20}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]{1,30}")
    BOOK_NAME_RE = re.compile(r"[\w \-:.,()'!?&\u00b7\uff1a\uff08\uff09\u300a\u300b]{1,30}")
    AUTHOR_RE = re.compile(r"[\w \-.,\u00b7]{1,20}")
    CATEGORY_RE = re.compile(r"[\w \-]{1,10}")
    PUBLISHER_RE = re.compile(r"[\w \-.,&()\u00b7]{1,30}")
    TEL_RE = re.compile(r"[0-9A-Za-z+\-@._ ()]{1,30}")
    DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
    INT_RE = re.compile(r"[0-9]{1,9}")

    @staticmethod
    def _text(value):
        if value is None:
            return ""
        return str(value).strip()

    def _check(self, value, pattern, field, required=True):
        text = self._text(value)
        if not text:
            if required:
                return False, f"{field} cannot be empty."
            return True, ""
        if len(text) > MAX_INPUT_LENGTH or _CONTROL_CHARS.search(text):
            return False, f"{field} contains illegal characters or is too long."
        if not pattern.fullmatch(text):
            return False, f"{field} contains invalid characters or exceeds the allowed length."
        return True, ""

    def validate_student_id(self, value):
        return self._check(value, self.STUDENT_ID_RE, "Student ID")

    def validate_name(self, value):
        return self._check(value, self.NAME_RE, "Name")

    def validate_password(self, value):
        if value is None or str(value).strip() == "":
            return False, "Password cannot be empty."
        text = str(value)
        if len(text) > 64 or _CONTROL_CHARS.search(text):
            return False, "Password contains illegal characters or is too long (max 64)."
        return True, ""

    def validate_tel(self, value):
        return self._check(value, self.TEL_RE, "Contact", required=False)

    def validate_book_id(self, value):
        return self._check(value, self.BOOK_ID_RE, "Book ID")

    def validate_book_name(self, value):
        return self._check(value, self.BOOK_NAME_RE, "Book title")

    def validate_author(self, value):
        return self._check(value, self.AUTHOR_RE, "Author")

    def validate_category(self, value):
        return self._check(value, self.CATEGORY_RE, "Category", required=False)

    def validate_publisher(self, value):
        return self._check(value, self.PUBLISHER_RE, "Publisher", required=False)

    def validate_date(self, value):
        text = self._text(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Use YYYY-MM-DD."
        try:
            datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date value. Use a real calendar date in YYYY-MM-DD format."
        return True, ""

    def validate_non_negative_int(self, value):
        text = self._text(value)
        if not self.INT_RE.fullmatch(text):
            return False, "Must be a non-negative whole number."
        return True, ""


validator = Validator()
