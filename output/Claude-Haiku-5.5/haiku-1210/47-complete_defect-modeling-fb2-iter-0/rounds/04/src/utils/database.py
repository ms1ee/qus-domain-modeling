"""SQLite access layer: connection pooling, transactions, safe operations and schema setup."""

import contextlib
import copy
import functools
import os
import queue
import sqlite3
import threading

from config.database import SQLITE_DB_PATH
from config.settings import (
    DB_CONNECT_TIMEOUT,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    POOL_SIZE,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
UNEXPECTED_ERROR_MESSAGE = "An unexpected error occurred. The operation was aborted."
TABLE_NAMES = ("user", "book", "user_book")


class BusinessRuleError(Exception):
    """A business rule was violated. The message is shown to the user."""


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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class _ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, db_path: str, size: int) -> None:
        self.db_path = db_path
        self.size = size
        self._idle: queue.Queue = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()
        self._closed = False

    def _open(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_CONNECT_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                conn = self._open()
                self._created += 1
                return conn
        try:
            return self._idle.get(timeout=DB_CONNECT_TIMEOUT)
        except queue.Empty as exc:
            raise sqlite3.OperationalError("Connection pool exhausted; please retry.") from exc

    def release(self, conn: sqlite3.Connection) -> None:
        if self._closed:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            return
        self._idle.put(conn)

    def close(self) -> None:
        self._closed = True
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


class DatabaseManager:
    """Provides pooled queries, updates and transactions against the SQLite file."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._pool: _ConnectionPool | None = None
        self._pool_path: str | None = None
        self._pool_lock = threading.Lock()

    def _get_pool(self) -> _ConnectionPool:
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close()
                self._pool = _ConnectionPool(self.db_path, POOL_SIZE)
                self._pool_path = self.db_path
            return self._pool

    def execute_query(self, sql: str, params=()) -> list[dict]:
        """Run a SELECT statement and return rows as dictionaries (empty list on error)."""
        pool = None
        conn = None
        try:
            pool = self._get_pool()
            conn = pool.acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql.strip()[:120]}")
            return []
        finally:
            if pool is not None and conn is not None:
                pool.release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run a single modifying statement; returns affected row count, or -1 on failure."""
        pool = None
        conn = None
        try:
            pool = self._get_pool()
            conn = pool.acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql.strip()[:120]}")
            return -1
        finally:
            if pool is not None and conn is not None:
                pool.release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside a BEGIN IMMEDIATE transaction; rolls back on any exception."""
        pool = self._get_pool()
        conn = pool.acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                self._rollback(conn)
                raise
            try:
                conn.execute("COMMIT")
            except sqlite3.Error:
                self._rollback(conn)
                raise
        finally:
            pool.release(conn)

    @staticmethod
    def _rollback(conn: sqlite3.Connection) -> None:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def test_connection(self) -> bool:
        """Open a fresh connection to the current database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_CONNECT_TIMEOUT)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close_all(self) -> None:
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close()
            self._pool = None
            self._pool_path = None


def _failure(default, message: str):
    if isinstance(default, tuple):
        return False, message
    return copy.copy(default)


def safe_operation(operation: str, default):
    """Decorator converting exceptions into user-friendly return values.

    For methods returning (bool, str) pass a tuple default such as (False, DB_ERROR_MESSAGE).
    """

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except BusinessRuleError as exc:
                return _failure(default, str(exc))
            except sqlite3.Error as exc:
                log_error(operation, f"database error: {exc}")
                return _failure(default, DB_ERROR_MESSAGE)
            except OSError as exc:
                log_error(operation, f"file error: {exc}")
                return _failure(default, f"File operation failed: {exc.strerror or exc}")
            except Exception as exc:  # noqa: BLE001 - keep the program running
                log_error(operation, f"unexpected error: {exc!r}")
                return _failure(default, UNEXPECTED_ERROR_MESSAGE)

        return wrapper

    return decorator


db_manager = DatabaseManager(SQLITE_DB_PATH)


def _ensure_default_admin(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
    if count:
        return
    exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone()
    if exists:
        conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
    else:
        conn.execute(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
    log_operation("INIT_ADMIN", "system", f"default administrator '{DEFAULT_ADMIN_ID}' created")


def init_database(verbose: bool = True) -> bool:
    """Create the PRD tables when missing and report the database status."""
    db_path = db_manager.db_path
    structures = {}
    try:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=DB_CONNECT_TIMEOUT, isolation_level=None)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            _ensure_default_admin(conn)
            for table in TABLE_NAMES:
                structures[table] = conn.execute(f"PRAGMA table_info({table})").fetchall()
        finally:
            conn.close()
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"  [Database] Failed to initialise database at {db_path}: {exc}")
        return False

    if verbose:
        print(f"  [Database] SQLite database file: {db_path}")
        status = "connected" if db_manager.test_connection() else "NOT connected"
        print(f"  [Database] Connection status: {status}")
        for table, columns in structures.items():
            print(f"  [Database] Table '{table}':")
            for column in columns:
                pk = " PRIMARY KEY" if column[5] else ""
                print(f"      - {column[1]} {column[2]}{pk}")
    log_system_event("DATABASE_INIT", f"schema verified at {db_path}")
    return True


init_database(verbose=False)
