"""Input validation helpers used by services and the command-line interface."""
import datetime
import re

MIN_PASSWORD_LENGTH = 8


def first_error(*results):
    """Return the first error message from (valid, message) tuples, or None."""
    for valid, message in results:
        if not valid:
            return message
    return None


class Validator:
    """Validates input formats and basic field rules. Each method returns (valid, error)."""

    @staticmethod
    def _clean(value):
        return "" if value is None else str(value).strip()

    def validate_student_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Student ID cannot be empty."
        if len(text) > 20:
            return False, "Student ID must be 20 characters or fewer."
        if not (text.isascii() and text.isalnum()):
            return False, "Student ID may only contain letters and digits (no special characters)."
        return True, ""

    def validate_password(self, value):
        text = "" if value is None else str(value)
        if text == "":
            return False, "Password cannot be empty."
        if text.strip() == "":
            return False, "Password cannot consist only of spaces."
        if text != text.strip():
            return False, "Password cannot start or end with spaces."
        if len(text) < MIN_PASSWORD_LENGTH:
            return False, f"Password is too weak: it must be at least {MIN_PASSWORD_LENGTH} characters long."
        if len(text) > 64:
            return False, "Password must be 64 characters or fewer."
        if not text.isprintable():
            return False, "Password contains invalid control characters."
        if not (any(ch.isalpha() for ch in text) and any(ch.isdigit() for ch in text)):
            return False, "Password is too weak: it must contain both letters and digits."
        return True, ""

    def validate_text(self, value, label, min_len, max_len, required=True):
        text = self._clean(value)
        if not text:
            if required:
                return False, f"{label} cannot be empty."
            return True, ""
        if len(text) < min_len or len(text) > max_len:
            return False, f"{label} must be {min_len}-{max_len} characters long."
        if not text.isprintable():
            return False, f"{label} contains invalid characters."
        return True, ""

    def validate_name(self, value):
        ok, message = self.validate_text(value, "Name", 1, 20)
        if not ok:
            return ok, message
        text = self._clean(value)
        if not all(ch.isalpha() or ch in " .-'" for ch in text):
            return False, ("Name may only contain letters (Chinese or English), spaces, "
                           "dots, hyphens and apostrophes.")
        return True, ""

    def validate_contact(self, value):
        text = self._clean(value)
        if not text:
            return True, ""
        if len(text) > 30:
            return False, "Contact information must be 30 characters or fewer."
        if not all(ch.isalnum() or ch in "@.+-() " for ch in text):
            return False, "Contact may only contain letters, digits and @ . + - ( ) spaces."
        return True, ""

    def validate_book_id(self, value):
        text = self._clean(value)
        if not text:
            return False, "Book ID cannot be empty."
        if len(text) > 30:
            return False, "Book ID must be 30 characters or fewer."
        if not re.fullmatch(r"[A-Za-z0-9\-]+", text):
            return False, "Book ID may only contain letters, digits and hyphens (ISBN format recommended)."
        return True, ""

    def validate_book_title(self, value):
        return self.validate_text(value, "Book title", 1, 30)

    def validate_author(self, value):
        return self.validate_text(value, "Author", 1, 20)

    def validate_category(self, value):
        return self.validate_text(value, "Category", 1, 10, required=False)

    def validate_publisher(self, value):
        return self.validate_text(value, "Publisher", 1, 30, required=False)

    def validate_date(self, value):
        text = self._clean(value)
        if not text:
            return False, "Date cannot be empty. Use the format YYYY-MM-DD."
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
            return False, "Invalid date format. Use YYYY-MM-DD (e.g. 2024-01-31)."
        try:
            datetime.datetime.strptime(text, "%Y-%m-%d")
        except ValueError:
            return False, "Invalid calendar date."
        return True, ""

    def validate_optional_date(self, value):
        if not self._clean(value):
            return True, ""
        return self.validate_date(value)

    def validate_non_negative_int(self, value, label="Value"):
        text = self._clean(value)
        if not text:
            return False, f"{label} cannot be empty."
        if not re.fullmatch(r"[0-9]+", text):
            return False, f"{label} must be a non-negative integer."
        if len(text) > 9:
            return False, f"{label} is too large."
        return True, ""


validator = Validator()
