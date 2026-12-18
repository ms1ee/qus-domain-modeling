"""SQLite database access layer.

Provides a small connection pool, parameterised query helpers and a
transaction context manager. Importing this module creates the PRD tables
(user, book, user_book) when they are missing.
"""

import contextlib
import os
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

TABLE_DDL = [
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
        CHECK (NumCanBorrow <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )
    """,
]

INDEX_DDL = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
]


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe connection pool for the SQLite database file."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = []  # list of (path, connection)
        self._lock = threading.RLock()

    def _create_connection(self, path):
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            path = self.db_path
            while self._pool:
                pool_path, conn = self._pool.pop()
                if pool_path == path:
                    return path, conn
                _safe_close(conn)
        return path, self._create_connection(path)

    def _release(self, path, conn):
        with self._lock:
            if path == self.db_path and len(self._pool) < DB_POOL_SIZE:
                self._pool.append((path, conn))
                return
        _safe_close(conn)

    def close_all(self):
        """Close every pooled connection (used at shutdown and before restores)."""
        with self._lock:
            for _, conn in self._pool:
                _safe_close(conn)
            self._pool.clear()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows. Returns [] on error."""
        try:
            path, conn = self._acquire()
        except sqlite3.Error as exc:
            log_error("database connection", str(exc))
            return []
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | sql={sql}")
            return []
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns affected rows, or -1 on error."""
        try:
            path, conn = self._acquire()
        except sqlite3.Error as exc:
            log_error("database connection", str(exc))
            return -1
        try:
            cursor = conn.execute(sql, tuple(params))
            conn.commit()
            return cursor.rowcount
        except sqlite3.Error as exc:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            log_error("database update", f"{exc} | sql={sql}")
            return -1
        finally:
            self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction.

        The transaction is committed when the block finishes normally and rolled
        back (and the exception re-raised) otherwise.
        """
        path, conn = self._acquire()
        try:
            if conn.in_transaction:
                conn.rollback()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current database path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Create the PRD tables and indexes if they are missing. Returns True on success."""
    try:
        ensure_directories()
        conn = sqlite3.connect(db_manager.db_path, timeout=DB_TIMEOUT_SECONDS)
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for ddl in TABLE_DDL + INDEX_DDL:
                conn.execute(ddl)
            conn.commit()
        finally:
            conn.close()
        log_system_event("database initialised", db_manager.db_path)
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("database initialisation", str(exc))
        print(f"Database initialisation error: {exc}")
        return False


def describe_tables():
    """Return a mapping of table name to its column information (PRAGMA table_info rows)."""
    result = {}
    for table in TABLE_NAMES:
        result[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
    return result


init_database()
