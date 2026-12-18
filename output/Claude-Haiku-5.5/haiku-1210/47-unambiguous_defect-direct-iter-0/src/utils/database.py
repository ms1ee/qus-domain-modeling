"""SQLite database access: connection pool, parameterized queries, transactions and schema setup.

Importing this module creates the PRD tables (user, book, user_book) if they are missing.
"""
import contextlib
import os
import queue
import re
import sqlite3
import threading

from config.settings import FILE_PATHS, DB_POOL_SIZE
from utils.logger import log_error


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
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
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)

_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class Transaction:
    """Wrapper passed to transaction bodies; exceptions propagate to the caller."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        return self._connection.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterized query helpers."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self._db_path = db_path
        self._pool_size = max(1, int(pool_size))
        self._pool = queue.Queue()
        self._open_count = 0
        self._lock = threading.RLock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._lock:
            self.close_all()
            self._db_path = value

    def _open_connection(self):
        directory = os.path.dirname(os.path.abspath(self._db_path))
        os.makedirs(directory, exist_ok=True)
        connection = sqlite3.connect(
            self._db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._open_count < self._pool_size:
                try:
                    connection = self._open_connection()
                except (sqlite3.Error, OSError) as exc:
                    raise DatabaseError(f"Cannot connect to database: {exc}") from exc
                self._open_count += 1
                return connection
        try:
            return self._pool.get(timeout=15)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def _release(self, connection):
        self._pool.put(connection)

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            while True:
                try:
                    connection = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    connection.close()
                except sqlite3.Error:
                    pass
                self._open_count -= 1

    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as dicts. Returns [] on failure."""
        connection = None
        try:
            connection = self._acquire()
            cursor = connection.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("query", f"{exc} | sql={sql}")
            return []
        finally:
            if connection is not None:
                self._release(connection)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode. Returns affected rows, or -1 on failure."""
        connection = None
        try:
            connection = self._acquire()
            cursor = connection.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("update", f"{exc} | sql={sql}")
            return -1
        finally:
            if connection is not None:
                self._release(connection)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically (BEGIN IMMEDIATE to lock writers).

        Yields a Transaction. Commits on success, rolls back on any exception.
        Database errors are raised as DatabaseError.
        """
        connection = self._acquire()
        try:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield Transaction(connection)
                connection.execute("COMMIT")
            except BaseException:
                try:
                    connection.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(connection)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        connection = None
        try:
            connection = sqlite3.connect(self._db_path, timeout=5)
            connection.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if connection is not None:
                connection.close()

    def table_exists(self, table_name):
        rows = self.execute_query(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table_name,)
        )
        return bool(rows)

    def describe_table(self, table_name):
        """Return column information (PRAGMA table_info) for a table."""
        if not _IDENTIFIER_RE.fullmatch(table_name or ""):
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database():
    """Create the PRD tables if they do not exist. Returns True on success."""
    try:
        with db_manager.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
    except DatabaseError:
        return False
    return True


init_database()
