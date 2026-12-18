"""SQLite access layer: connection pool, transactions, schema creation and diagnostics."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DATABASE_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
    Name VARCHAR(20) NOT NULL,              -- Name
    Password VARCHAR(32) NOT NULL,          -- Password (MD5 hash)
    IsAdmin INTEGER DEFAULT 0,              -- 0: regular user, 1: administrator
    tel VARCHAR(30),                        -- Contact information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,          -- Book title
    BookId CHAR(30) PRIMARY KEY,            -- Book ID
    Auth VARCHAR(20) NOT NULL,              -- Author
    Category VARCHAR(10),                   -- Category
    Publisher VARCHAR(30),                  -- Publisher
    PublishTime DATE,                       -- Publication date
    NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),       -- Stock quantity
    NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),   -- Available for loan
    NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),   -- Reservations
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumCanBorrow <= NumStorage),
    CHECK (NumBookinged <= NumStorage)
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),   -- Student ID
    BookId CHAR(30) NOT NULL REFERENCES book(BookId),         -- Book ID
    BorrowTime DATE NOT NULL,                                 -- Borrow time
    ReturnTime DATE,                                          -- Return time
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),  -- 0 returned, 1 borrowed
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),     -- 0 not reserved, >0 queue position
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId)
)
"""

INDEX_SQL = "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)"

TABLE_NAMES = ("user", "book", "user_book")
TABLE_STATEMENTS = [USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL, INDEX_SQL]


def _close_quietly(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _friendly_message(exc):
    if isinstance(exc, sqlite3.IntegrityError):
        return "The operation conflicts with existing data (duplicate or missing reference)."
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
        return "The database is busy. Please try again shortly."
    return "A database error occurred. Please try again."


def rows_to_dicts(cursor):
    """Convert all rows of a cursor into a list of dictionaries keyed by column name."""
    columns = [column[0] for column in cursor.description] if cursor.description else []
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def tx_query(conn, sql, params=()):
    """Run a SELECT inside an open transaction and return dictionaries."""
    cursor = conn.execute(sql, tuple(params))
    return rows_to_dicts(cursor)


def tx_update(conn, sql, params=()):
    """Run a DML statement inside an open transaction. Returns the affected row count."""
    cursor = conn.execute(sql, tuple(params))
    return cursor.rowcount


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)

    def _open_connection(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        path = self.db_path
        while True:
            try:
                item_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if item_path == path:
                return path, conn
            _close_quietly(conn)
        try:
            return path, self._open_connection(path)
        except (sqlite3.Error, OSError) as exc:
            log_error("database connect", str(exc))
            raise DatabaseError(
                "Unable to connect to the database. Please check the database file and permissions."
            ) from exc

    def _release(self, path, conn):
        if path == self.db_path:
            try:
                self._pool.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        _close_quietly(conn)

    def _build_error(self, exc, operation):
        log_error(f"database {operation}", str(exc))
        return DatabaseError(_friendly_message(exc))

    @contextlib.contextmanager
    def connection(self):
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Open a write transaction (BEGIN IMMEDIATE). Commits on success, rolls back on error."""
        path, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            self._release(path, conn)
            raise self._build_error(exc, "transaction") from exc
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            self._release(path, conn)
            if isinstance(exc, sqlite3.Error):
                raise self._build_error(exc, "transaction") from exc
            raise
        self._release(path, conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return rows_to_dicts(cursor)
        except sqlite3.Error as exc:
            raise self._build_error(exc, "query") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            raise self._build_error(exc, "update") from exc

    def test_connection(self):
        """Open a new connection to the current db_path and check it responds."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                _close_quietly(conn)


db_manager = DatabaseManager(DATABASE_PATH)


def create_tables():
    """Create the user, book and user_book tables when they are missing."""
    for statement in TABLE_STATEMENTS:
        db_manager.execute_update(statement)


def describe_tables():
    """Return a textual description of the table structures and row counts."""
    lines = []
    for table in TABLE_NAMES:
        lines.append(f"Table '{table}':")
        for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            lines.append(f"  - {column['name']:<14} {(column['type'] or 'TEXT'):<14} {' '.join(flags)}")
        count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
        lines.append(f"  rows: {count}")
    return "\n".join(lines)


def init_database(verbose=True):
    """Check the connection, create the PRD tables and report the status. Returns bool."""
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED: cannot open database at {db_manager.db_path}")
        return False
    try:
        create_tables()
        if verbose:
            print(f"[DB] Connection OK. Database file: {db_manager.db_path}")
            print(describe_tables())
        log_system_event("database initialized", db_manager.db_path)
        return True
    except DatabaseError as exc:
        if verbose:
            print(f"[DB] Initialization failed: {exc}")
        log_error("database init", str(exc))
        return False


def _bootstrap_tables():
    try:
        create_tables()
    except DatabaseError:
        pass  # already logged; the program keeps running and reports errors per operation


_bootstrap_tables()
