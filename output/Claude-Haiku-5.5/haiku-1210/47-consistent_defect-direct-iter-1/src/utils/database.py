"""SQLite access layer: connection pool, transactions and schema setup."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.database import DATABASE_CONFIG
from utils.logger import log_error, log_system_event


class BusinessRuleError(Exception):
    """Raised inside a transaction to roll it back and show a message to the user."""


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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
)


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers."""

    def __init__(self):
        self.db_path = DATABASE_CONFIG["sqlite_path"]
        self._pool_size = int(DATABASE_CONFIG.get("pool_size", 5))
        self._timeout = float(DATABASE_CONFIG.get("busy_timeout_seconds", 10.0))
        self._lock = threading.RLock()
        self._pool = None
        self._pool_path = None

    def _open_connection(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=self._timeout,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool = queue.Queue(maxsize=self._pool_size)
                self._pool_path = self.db_path
            pool, path = self._pool, self._pool_path
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            conn = self._open_connection(path)
        return pool, conn

    def _release(self, pool, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            conn.close()
            return
        with self._lock:
            if pool is self._pool:
                try:
                    pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        conn.close()

    def _close_pool_locked(self):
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
        self._pool_path = None

    def reset_pool(self):
        """Close all pooled connections (used after switching database file)."""
        with self._lock:
            self._close_pool_locked()

    @contextlib.contextmanager
    def connection(self):
        """Borrow a connection from the pool and return it afterwards."""
        pool, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(pool, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on any error."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def execute_query(self, sql, params=()):
        """Run a SELECT statement. Returns a list of dicts (empty list on error)."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database_query", str(exc))
            return []

    def execute_update(self, sql, params=()):
        """Run a single write statement. Returns the affected row count (0 on error)."""
        try:
            with self.connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("database_update", str(exc))
            return 0

    def test_connection(self):
        """Open a brand-new connection to the current database file."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=self._timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def initialize_schema(self):
        """Create the PRD tables if they are missing."""
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("schema_init", str(exc))
            return False


def tx_query(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def tx_one(conn, sql, params=()):
    rows = tx_query(conn, sql, params)
    return rows[0] if rows else None


def tx_scalar(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row is not None and row[0] is not None else 0


def tx_exec(conn, sql, params=()):
    return conn.execute(sql, tuple(params)).rowcount


def perform_transaction(work):
    """Run work(conn) atomically.

    Returns (True, result) on success or (False, message) on failure.
    """
    try:
        with db_manager.transaction() as conn:
            result = work(conn)
        return True, result
    except BusinessRuleError as exc:
        return False, str(exc)
    except sqlite3.Error as exc:
        log_error("transaction", f"database error: {exc}")
        return False, "A database error occurred; the operation was cancelled."


db_manager = DatabaseManager()


def init_database():
    """Check the connection, create tables and print their structure.

    Returns True when the database is usable.
    """
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection status: FAILED (check the path and file permissions).")
        return False
    print("Connection status: OK")
    if not db_manager.initialize_schema():
        print("Schema initialization failed.")
        return False
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            print(f"Table '{table}' is missing or inaccessible.")
            return False
        print(f"Table '{table}' structure:")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"  {column['name']:<14} {column['type']:<14} {' '.join(flags)}")
    log_system_event("database_init", "tables verified: " + ", ".join(TABLE_NAMES))
    return True


def _bootstrap_schema():
    try:
        db_manager.initialize_schema()
    except Exception as exc:  # never crash on import
        log_error("bootstrap", str(exc))


_bootstrap_schema()
