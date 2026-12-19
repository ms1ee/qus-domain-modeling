"""Shared exception types and messages for the service layer."""
import sqlite3

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
DB_EXCEPTIONS = (sqlite3.Error, OSError)


class BusinessError(Exception):
    """Raised when a business rule prevents an operation from completing."""
