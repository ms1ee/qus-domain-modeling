"""Input validation rules shared by services and the command-line interface."""
import datetime
import re

FORBIDDEN_CHARS = re.compile(r"[<>;'\"`\\\x00-\x1f\x7f]")
STUDENT_ID_PATTERN = re.compile(r"[A-Za-z0-9]+")
NAME_PATTERN = re.compile(r"[\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z .\-]*")
BOOK_ID_PATTERN = re.compile(r"[A-Za-z0-9\-]+")
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
PHONE_PATTERN = re.compile(r"\+?[0-9][0-9\- ]{4,28}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
INT_PATTERN = re.compile(r"\d{1,9}")

PASSWORD_MIN_LENGTH = 6
PASSWORD_MAX_LENGTH = 32
DATE_FORMAT_HINT = "Date must use the YYYY-MM-DD format (e.g. 2024-05-31)."


def clean_text(value):
    if value is None:
        return ""
    return str(value).strip()


def clean_optional(value):
    text = clean_text(value)
    return text or None


class Validator:
    def _check_text(self, value, field, max_len, required=True):
        text = clean_text(value)
        if not text:
            return (False, f"{field} cannot be empty.") if required else (True, "")
        if len(text) > max_len:
            return False, f"{field} must be at most {max_len} characters (you entered {len(text)})."
        if FORBIDDEN_CHARS.search(text):
            return False, f"{field} contains illegal characters (quotes, angle brackets, semicolons, backslashes or control characters)."
        return True, ""

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be at most 20 characters."
        if not STUDENT_ID_PATTERN.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_name(self, value):
        ok, msg = self._check_text(value, "Name", 20)
        if not ok:
            return ok, msg
        if not NAME_PATTERN.fullmatch(clean_text(value)):
            return False, "Name may only contain Chinese characters, English letters, spaces, dots or hyphens."
        return True, ""

    def validate_password(self, value):
        if value is None:
            return False, "Password cannot be empty."
        text = str(value)
        if text.strip() == "":
            return False, "Password cannot be empty."
        if len(text) < PASSWORD_MIN_LENGTH:
            return False, f"Password is too weak: it must be at least {PASSWORD_MIN_LENGTH} characters."
        if len(text) > PASSWORD_MAX_LENGTH:
            return False, f"Password must be at most {PASSWORD_MAX_LENGTH} characters."
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be at most 30 characters."
        if PHONE_PATTERN.fullmatch(text) or EMAIL_PATTERN.fullmatch(text):
            return True, ""
        return False, "Contact must be a phone number (digits, +, -, spaces) or an e-mail address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be at most 30 characters."
        if not BOOK_ID_PATTERN.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_name(self, value):
        return self._check_text(value, "Book title", 30)

    def validate_author(self, value):
        return self._check_text(value, "Author", 20)

    def validate_category(self, value):
        return self._check_text(value, "Category", 10, required=False)

    def validate_publisher(self, value):
        return self._check_text(value, "Publisher", 30, required=False)

    def validate_date(self, value):
        """Strict YYYY-MM-DD: no surrounding whitespace, no time part, must be a real calendar date.

        date objects are accepted as already-valid dates.
        """
        if isinstance(value, datetime.date):
            return True, ""
        if value is None:
            return False, DATE_FORMAT_HINT
        text = str(value)
        if text != text.strip() or not DATE_PATTERN.fullmatch(text):
            return False, DATE_FORMAT_HINT
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, f"This date does not exist. {DATE_FORMAT_HINT}"
        return True, ""

    def validate_optional_date(self, value):
        if isinstance(value, datetime.date):
            return True, ""
        if not clean_text(value):
            return True, ""
        return self.validate_date(clean_text(value))

    def validate_non_negative_int(self, value):
        text = clean_text(value)
        if not text:
            return False, "A number is required."
        if not INT_PATTERN.fullmatch(text):
            return False, "Value must be a non-negative integer (up to 9 digits)."
        return True, ""


validator = Validator()
