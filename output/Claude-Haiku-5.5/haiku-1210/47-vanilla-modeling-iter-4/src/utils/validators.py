"""Input validation helpers used by the command-line layer and the service layer."""
import datetime
import re


def clean_text(value) -> str:
    """Convert a value to a stripped string ('' when the value is None)."""
    return "" if value is None else str(value).strip()


class Validator:
    """Validation rules for user, book and circulation inputs.

    Every validate_* method returns a tuple (bool valid, str error_message).
    """

    STUDENT_ID_RE = re.compile(r"[A-Za-z0-9]+")
    NAME_RE = re.compile(r"[\u4e00-\u9fa5A-Za-z][\u4e00-\u9fa5A-Za-z .'\-]*")
    TEL_PHONE_RE = re.compile(r"\+?[0-9][0-9 \-()]{4,28}")
    TEL_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
    BOOK_ID_RE = re.compile(r"[A-Za-z0-9\-]+")
    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

    def has_control_chars(self, text) -> bool:
        """Return True when the text contains control characters."""
        return bool(self.CONTROL_RE.search(str(text)))

    def validate_student_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID cannot exceed 20 characters."
        if not self.STUDENT_ID_RE.fullmatch(text):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        raw = "" if value is None else str(value)
        if raw.strip() == "":
            return False, "Password cannot be empty."
        if len(raw) < 6:
            return False, "Password must be at least 6 characters long."
        if len(raw) > 32:
            return False, "Password cannot exceed 32 characters."
        return True, ""

    def validate_name(self, value):
        text = clean_text(value)
        if not text:
            return False, "Name cannot be empty."
        if len(text) > 20:
            return False, "Name cannot exceed 20 characters."
        if not self.NAME_RE.fullmatch(text):
            return False, ("Name may only contain Chinese characters, English letters, "
                           "spaces, dots, apostrophes and hyphens.")
        return True, ""

    def validate_tel(self, value):
        text = clean_text(value)
        if not text:
            return False, "Contact information cannot be empty."
        if len(text) > 30:
            return False, "Contact information cannot exceed 30 characters."
        if self.TEL_PHONE_RE.fullmatch(text) or self.TEL_EMAIL_RE.fullmatch(text):
            return True, ""
        return False, "Contact must be a valid phone number or email address."

    def validate_book_id(self, value):
        text = clean_text(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID cannot exceed 30 characters."
        if not self.BOOK_ID_RE.fullmatch(text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN recommended)."
        return True, ""

    def validate_book_title(self, value):
        text = clean_text(value)
        if not text:
            return False, "Title cannot be empty."
        if len(text) > 30:
            return False, "Title cannot exceed 30 characters."
        if self.has_control_chars(text):
            return False, "Title contains illegal control characters."
        return True, ""

    def validate_author(self, value):
        text = clean_text(value)
        if not text:
            return False, "Author cannot be empty."
        if len(text) > 20:
            return False, "Author cannot exceed 20 characters."
        if self.has_control_chars(text):
            return False, "Author contains illegal control characters."
        return True, ""

    def validate_category(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 10:
            return False, "Category cannot exceed 10 characters."
        if self.has_control_chars(text):
            return False, "Category contains illegal control characters."
        return True, ""

    def validate_publisher(self, value):
        text = clean_text(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Publisher cannot exceed 30 characters."
        if self.has_control_chars(text):
            return False, "Publisher contains illegal control characters."
        return True, ""

    def validate_stock(self, value):
        text = clean_text(value)
        try:
            number = int(text)
        except ValueError:
            return False, "Stock quantity must be a whole number."
        if number < 0:
            return False, "Stock quantity cannot be negative."
        if number > 1000000:
            return False, "Stock quantity is unreasonably large."
        return True, ""

    def validate_date(self, value):
        text = clean_text(value)
        if not text:
            return False, "Date cannot be empty. Use the YYYY-MM-DD format."
        if not self.DATE_RE.fullmatch(text):
            return False, "Date must use the YYYY-MM-DD format."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Date is not a valid calendar date."
        return True, ""


validator = Validator()
