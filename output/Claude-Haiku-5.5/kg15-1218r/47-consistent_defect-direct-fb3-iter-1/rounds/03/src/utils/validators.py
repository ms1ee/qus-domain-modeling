"""Input validation helpers. Every method returns (is_valid, error_message)."""
import datetime
import re


class Validator:
    """Validation rules for user, book, and circulation input."""

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    PHONE_RE = re.compile(r"\+?[0-9][0-9\- ()]{4,28}")
    EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def _check_text(self, value, label, min_len, max_len):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if self.CONTROL_RE.search(text):
            return False, f"{label} contains invalid control characters."
        return True, ""

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        """Non-blank password of 6-32 characters (PRD 3.2.1: matches the stored column size)."""
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty or blank."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(self._clean(value)):
            return False, "Name may only contain Chinese or English letters, spaces, periods, apostrophes and hyphens."
        return True, ""

    def validate_book_title(self, value):
        return self._check_text(value, "Book title", 1, 30)

    def validate_book_id(self, value):
        """Book ID: non-empty, 1-30 characters (PRD 3.2.2). ISBN format is recommended, not enforced."""
        return self._check_text(value, "Book ID", 1, 30)

    def validate_author(self, value):
        ok, msg = self._check_text(value, "Author", 1, 20)
        if not ok:
            return ok, msg
        if not self.NAME_RE.fullmatch(self._clean(value)):
            return False, "Author may only contain Chinese or English letters, spaces, periods, apostrophes and hyphens."
        return True, ""

    def validate_category(self, value):
        """Optional: empty is valid."""
        if not self._clean(value):
            return True, ""
        return self._check_text(value, "Category", 1, 10)

    def validate_publisher(self, value):
        """Optional: empty is valid."""
        if not self._clean(value):
            return True, ""
        return self._check_text(value, "Publisher", 1, 30)

    def validate_tel(self, value):
        """Optional contact: phone number or e-mail address, up to 30 characters."""
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.PHONE_RE.fullmatch(text) or self.EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or e-mail address."

    def validate_date(self, value):
        """YYYY-MM-DD date validation. date/datetime objects are accepted as already-valid dates."""
        if isinstance(value, datetime.date):
            return True, ""
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty."
        if not self.DATE_RE.fullmatch(text):
            return False, "Invalid date format. Please use YYYY-MM-DD."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid date. Please enter a real calendar date."
        return True, ""

    def validate_non_negative_int(self, value, label="Value"):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if not re.fullmatch(r"\d+", text):
            return False, f"{label} must be a non-negative whole number."
        return True, ""


validator = Validator()
