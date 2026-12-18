"""SQLite database access layer.

Provides a connection pool, parameterized query helpers, and ACID transactions
(BEGIN IMMEDIATE / COMMIT / ROLLBACK). Importing this module creates the PRD
tables (user, book, user_book) if they are missing.
"""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from utils.logger import log_error

TABLE_NAMES = ("user", "book", "user_book")

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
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
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
)
"""

TABLE_STATEMENTS = (USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL)


class RuleViolation(Exception):
    """Raised inside a transaction when a business rule rejects an operation."""


def query_on(conn, sql, params=()) -> list:
    """Run a SELECT on an open connection and return rows as dictionaries."""
    cursor = conn.execute(sql, tuple(params))
    return [dict(row) for row in cursor.fetchall()]


def update_on(conn, sql, params=()) -> int:
    """Run an INSERT/UPDATE/DELETE on an open connection; return the row count."""
    cursor = conn.execute(sql, tuple(params))
    return cursor.rowcount


def remove_from_queue(conn, book_id, position) -> None:
    """Shift the reservation queue after the entry at ``position`` leaves it.

    The caller must update or delete the leaving user's own row.
    """
    update_on(
        conn,
        "UPDATE user_book SET BookingState = BookingState - 1, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    update_on(
        conn,
        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END, "
        "UpdateTime = CURRENT_TIMESTAMP WHERE BookId = ?",
        (book_id,),
    )


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = str(db_path or settings.DATABASE_PATH)
        self.pool_size = int(pool_size or settings.DB_POOL_SIZE)
        self._pool = None
        self._pool_path = None
        self._created = 0
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    @property
    def write_lock(self):
        """Lock serializing write transactions (also used by backups)."""
        return self._write_lock

    # ----- connection pool -------------------------------------------------

    def _create_connection(self, path):
        conn = sqlite3.connect(
            path,
            timeout=settings.DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _reset_pool_locked(self):
        if self._pool is not None:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
        self._pool = None
        self._created = 0

    def _acquire(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._reset_pool_locked()
                self._pool = queue.Queue()
                self._pool_path = self.db_path
            pool = self._pool
            path = self._pool_path
            try:
                return pool.get_nowait()
            except queue.Empty:
                pass
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._create_connection(path)
            except sqlite3.Error:
                with self._pool_lock:
                    self._created = max(0, self._created - 1)
                raise
        return pool.get(timeout=settings.DB_TIMEOUT_SECONDS)

    def _release(self, conn):
        with self._pool_lock:
            pool = self._pool
        if pool is None:
            conn.close()
            return
        try:
            pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close all pooled connections."""
        with self._pool_lock:
            self._reset_pool_locked()

    # ----- public API ------------------------------------------------------

    def test_connection(self) -> bool:
        """Open a new connection to ``db_path`` and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("database connection", str(exc))
            return False

    def initialize_schema(self) -> bool:
        """Create the PRD tables if they do not exist."""
        conn = None
        try:
            with self._write_lock:
                conn = self._acquire()
                for statement in TABLE_STATEMENTS:
                    conn.execute(statement)
            return True
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("schema initialization", str(exc))
            return False
        finally:
            if conn is not None:
                self._release(conn)

    def get_table_info(self, table: str) -> list:
        """Return column metadata (PRAGMA table_info) for a known table."""
        if table not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")

    def execute_query(self, sql, params=()) -> list:
        """Run a parameterized SELECT and return a list of dict rows.

        Returns an empty list when a database error occurs.
        """
        conn = None
        try:
            conn = self._acquire()
            return query_on(conn, sql, params)
        except (sqlite3.Error, queue.Empty) as exc:
            log_error("database query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()) -> bool:
        """Run a parameterized write inside its own transaction; return success."""
        try:
            with self.transaction() as conn:
                update_on(conn, sql, params)
            return True
        except (sqlite3.Error, queue.Empty) as exc:
            log_error("database update", f"{exc} | SQL: {sql}")
            return False

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside a write transaction.

        The transaction is committed on normal exit and rolled back on any
        exception, which is re-raised to the caller.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    self._rollback(conn)
                    raise
            finally:
                self._release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass


db_manager = DatabaseManager()


def _bootstrap_schema():
    try:
        os.makedirs(os.path.dirname(db_manager.db_path), exist_ok=True)
    except OSError as exc:
        log_error("database directory", str(exc))
    db_manager.initialize_schema()


def init_database() -> bool:
    """Report connection status, ensure the tables exist, and show their structure."""
    print("Initializing database...")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Could not connect to the database. Check the file path and permissions.")
        return False
    print("[OK] Database connection established.")
    if not db_manager.initialize_schema():
        print("[ERROR] Could not create or verify the database tables.")
        return False
    print("[OK] Tables verified: " + ", ".join(TABLE_NAMES))
    for table in TABLE_NAMES:
        print(f"Table '{table}':")
        for column in db_manager.get_table_info(table):
            flags = []
            if column.get("pk"):
                flags.append("PRIMARY KEY")
            if column.get("notnull"):
                flags.append("NOT NULL")
            suffix = (" " + " ".join(flags)) if flags else ""
            print(f"  - {column.get('name')} {column.get('type') or ''}{suffix}")
    return True


_bootstrap_schema()
