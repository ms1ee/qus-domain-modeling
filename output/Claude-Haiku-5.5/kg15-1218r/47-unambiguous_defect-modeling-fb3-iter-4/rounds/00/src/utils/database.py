"""SQLite database access layer with a simple connection pool.

Importing this module creates the PRD tables (user, book, user_book) when they
are missing and seeds a default administrator account.
"""
import contextlib
import functools
import os
import queue
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

GENERIC_DB_ERROR = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,
        BookId CHAR(30) PRIMARY KEY,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book (BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Owns the SQLite file path, a connection pool and the write lock."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError as exc:
            log_error("DB_INIT", f"cannot create database directory: {exc}")

    def _create_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        """Take a connection from the pool, creating one when the pool is empty."""
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def release(self, conn):
        """Return a connection to the pool, closing it if the pool is full."""
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextlib.contextmanager
    def connection(self):
        conn = self.acquire()
        try:
            yield conn
        finally:
            self.release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside a write transaction; commit on success, roll back on error."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    log_error("TRANSACTION", f"BEGIN failed: {exc}")
                    raise DatabaseError("Could not start transaction.") from exc
                try:
                    yield conn
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("TRANSACTION", str(exc))
                    raise DatabaseError("Database transaction failed.") from exc
                except BaseException:
                    self._rollback(conn)
                    raise

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("QUERY", str(exc))
            raise DatabaseError("Database query failed.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (autocommit) and return the affected row count."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("UPDATE", str(exc))
                raise DatabaseError("Database update failed.") from exc

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECTION", str(exc))
            return False

    def initialize_schema(self):
        """Create the PRD tables if missing and seed the default administrator."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            row = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()
            if int(row["c"]) == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", f"Default administrator '{DEFAULT_ADMIN_ID}' created")
        return True


def db_safe(fallback=None):
    """Decorator: convert database exceptions into the fallback return value."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (DatabaseError, sqlite3.Error) as exc:
                log_error(func.__name__, str(exc))
                return fallback

        return wrapper

    return decorator


def get_table_structure():
    """Return {table_name: [column info dicts]} for the PRD tables (None if inaccessible)."""
    structure = {}
    for table in TABLE_NAMES:
        try:
            structure[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError:
            structure[table] = None
    return structure


def init_database():
    """Check the connection, ensure the schema exists and print the table structure."""
    ensure_directories()
    print(f"Database file        : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection  : FAILED (check the database path and permissions)")
        return False
    print("Database connection  : OK")
    try:
        db_manager.initialize_schema()
    except DatabaseError as exc:
        print(f"Schema initialization: FAILED ({exc})")
        return False
    structure = get_table_structure()
    for table in TABLE_NAMES:
        columns = structure.get(table)
        if columns is None:
            print(f"Table '{table}': NOT accessible")
            return False
        print(f"Table '{table}': OK ({len(columns)} columns)")
        for column in columns:
            pk_mark = "PK" if column.get("pk") else ""
            print(f"    - {column['name']:<14} {str(column.get('type') or ''):<16} {pk_mark}")
    log_system_event("DB_INIT", "Database connection and schema verified")
    return True


db_manager = DatabaseManager(FILE_PATHS["db_path"])


def _bootstrap():
    ensure_directories()
    try:
        db_manager.initialize_schema()
    except Exception as exc:  # the program must keep running even if bootstrap fails
        log_error("BOOTSTRAP", str(exc))


_bootstrap()
