"""SQLite database access layer: connection pooling, transactions and schema setup.

Notes on the schema (SQLite flavour of the PRD design):
  * book.BookId is the primary key, so a book ID identifies exactly one book record.
  * user_book uses a surrogate LoanId key so that one user may hold up to two copies
    of the same book, and so that reservation rows can coexist with loan rows.
"""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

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

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BorrowState)",
)


def _rows_to_dicts(cursor):
    """Convert the rows of a cursor into a list of dicts keyed by column name."""
    if cursor.description is None:
        return []
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


class DatabaseManager:
    """Manages SQLite connections through a small pool and provides transactions."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0
        self._lock = threading.RLock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError as exc:
            raise sqlite3.OperationalError(f"cannot create database directory: {exc}") from exc
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
            if self._created < self.pool_size:
                conn = self._open_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty:
            raise sqlite3.OperationalError("no database connection available (pool exhausted)")

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
            self._pool.put_nowait(conn)
            return
        except (sqlite3.Error, queue.Full):
            pass
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._lock:
            self._created = max(0, self._created - 1)

    @contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of the with-block."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside a write transaction.

        Yields a cursor. The transaction is committed when the block finishes normally
        and rolled back if any exception is raised.
        """
        with self._write_lock:
            with self.connection() as conn:
                cursor = conn.cursor()
                cursor.execute("BEGIN IMMEDIATE")
                try:
                    yield cursor
                    conn.commit()
                except BaseException:
                    conn.rollback()
                    raise

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT (or PRAGMA) and return rows as dicts. Returns [] on error."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return _rows_to_dicts(cursor)
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and commit. Returns True on success, False on error."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    conn.execute(sql, tuple(params))
                    conn.commit()
                return True
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                return False

    def fetch(self, cursor, sql, params=()):
        """Run a SELECT on a transaction cursor and return rows as dicts."""
        cursor.execute(sql, tuple(params))
        return _rows_to_dicts(cursor)

    # ----- diagnostics -----------------------------------------------------
    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = self._open_connection()
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def table_exists(self, table):
        rows = self.execute_query(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,))
        return bool(rows)

    def get_table_info(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        info = {}
        for table in TABLE_NAMES:
            info[table] = self.execute_query(f"PRAGMA table_info({table})")
        return info

    def close_all(self):
        """Close all pooled connections (used on shutdown and before restoring backups)."""
        with self._lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
                self._created = max(0, self._created - 1)


ensure_directories()
db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database(verbose=False):
    """Create the PRD tables if they are missing and seed the default administrator.

    Returns True when the schema is ready, False on failure (the error is logged).
    """
    try:
        with db_manager.transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)
            rows = db_manager.fetch(cursor, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
            if rows[0]["total"] == 0:
                cursor.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", "default administrator account created")
        log_system_event("DB_INIT", "schema verified")
        if verbose:
            print("Database schema verified.")
        return True
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False


init_database()
