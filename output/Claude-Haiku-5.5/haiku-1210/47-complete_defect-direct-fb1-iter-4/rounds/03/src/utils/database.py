"""SQLite data access layer.

Provides a connection pool, write locking, explicit transactions and schema
creation for the ``user``, ``book`` and ``user_book`` tables.
"""

import os
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_SETTINGS, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event

GENERIC_DB_ERROR = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")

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
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseError(Exception):
    """Raised when a write or transaction fails. The message is safe to show users."""


class Transaction:
    """Wraps a connection that is inside an explicit transaction."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        cursor = self._connection.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        return self._connection.execute(sql, tuple(params)).rowcount

    def scalar(self, sql, params=()):
        rows = self.query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))


class DatabaseManager:
    """Manages SQLite connections, a small connection pool and transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or DATABASE_SETTINGS["sqlite_path"]
        self._lock = threading.RLock()
        self._idle = []
        self._pool_path = None
        self._pool_size = DB_POOL_SIZE

    # ----------------------------------------------------------- connections
    def _open_connection(self):
        parent = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(parent, exist_ok=True)
        connection = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self.close_all()
                self._pool_path = self.db_path
            if self._idle:
                return self._idle.pop()
        return self._open_connection()

    def _release(self, connection, healthy=True):
        if connection is None:
            return
        if healthy:
            with self._lock:
                if self._pool_path == self.db_path and len(self._idle) < self._pool_size:
                    self._idle.append(connection)
                    return
        try:
            connection.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            for connection in self._idle:
                try:
                    connection.close()
                except sqlite3.Error:
                    pass
            self._idle = []
            self._pool_path = None

    def set_db_path(self, path):
        """Switch to another SQLite file and make sure the schema exists."""
        with self._lock:
            self.close_all()
            self.db_path = path
            self.init_tables()

    @staticmethod
    def _raise_database_error(operation, sql, exc):
        log_error(operation, f"{type(exc).__name__}: {exc} | sql={sql}")
        raise DatabaseError(GENERIC_DB_ERROR) from exc

    @staticmethod
    def _rollback(connection):
        if connection is None:
            return
        try:
            connection.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # --------------------------------------------------------------- queries
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows.

        On a database or connection error the error is logged and an empty
        list is returned, so the application keeps running.
        """
        connection = None
        healthy = True
        try:
            connection = self._acquire()
            cursor = connection.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            healthy = False
            log_error("query", f"{type(exc).__name__}: {exc} | sql={sql}")
            return []
        finally:
            self._release(connection, healthy)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement; returns the affected row count.

        Raises DatabaseError on failure so callers can report it.
        """
        connection = None
        healthy = True
        with self._lock:
            try:
                connection = self._acquire()
                cursor = connection.execute(sql, tuple(params))
                return cursor.rowcount
            except (sqlite3.Error, OSError) as exc:
                healthy = False
                self._raise_database_error("update", sql, exc)
            finally:
                self._release(connection, healthy)

    def scalar(self, sql, params=()):
        """Return the first column of the first row, or None."""
        rows = self.execute_query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    @contextmanager
    def transaction(self):
        """Run a block atomically. Yields a Transaction; commits on success, rolls back on error."""
        with self._lock:
            connection = None
            healthy = True
            try:
                connection = self._acquire()
                connection.execute("BEGIN IMMEDIATE")
                yield Transaction(connection)
                connection.execute("COMMIT")
            except (sqlite3.Error, OSError) as exc:
                healthy = False
                self._rollback(connection)
                self._raise_database_error("transaction", "", exc)
            except BaseException:
                self._rollback(connection)
                raise
            finally:
                self._release(connection, healthy)

    # ---------------------------------------------------------------- admin
    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        connection = None
        try:
            connection = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            connection.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", f"{type(exc).__name__}: {exc}")
            return False
        finally:
            if connection is not None:
                connection.close()

    def init_tables(self):
        """Create the user, book and user_book tables if they are missing."""
        for statement in SCHEMA_STATEMENTS:
            self.execute_update(statement)

    def get_table_structure(self, table_name):
        """Return column information (name, type, notnull, pk) for a known table."""
        if table_name not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager()


def init_database():
    """Create the schema in the configured database. Returns True on success."""
    db_manager.init_tables()
    log_system_event("DB_INIT", f"schema verified for {db_manager.db_path}")
    return True


try:
    init_database()
except DatabaseError:
    # The error has already been logged; the application will report it on startup.
    pass
