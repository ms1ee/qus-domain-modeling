"""SQLite database access: connection pool, transactions and schema management."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import BUSINESS_RULES, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails."""


TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small reusable connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or FILE_PATHS["database"]
        self.pool_size = pool_size or BUSINESS_RULES["connection_pool_size"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._pool_path = self.db_path

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _reset_pool_if_needed(self):
        if self._pool_path != self.db_path:
            self.close()
            self._pool_path = self.db_path

    def _checkout(self):
        """Return a pooled connection (caller must hold the lock)."""
        self._reset_pool_if_needed()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        try:
            return self._connect()
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", str(exc))
            raise DatabaseError("Unable to connect to the database.") from exc

    def _release(self, conn):
        if self._pool_path == self.db_path and not self._pool.full():
            self._pool.put_nowait(conn)
        else:
            conn.close()

    def close(self):
        """Close every pooled connection."""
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

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dicts."""
        with self._lock:
            conn = self._checkout()
            try:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
            except sqlite3.Error as exc:
                log_error("execute_query", str(exc))
                raise DatabaseError(str(exc)) from exc
            finally:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        with self._lock:
            conn = self._checkout()
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", str(exc))
                raise DatabaseError(str(exc)) from exc
            finally:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction.

        The transaction is committed on success and rolled back on any error.
        sqlite3 errors are converted to DatabaseError.
        """
        with self._lock:
            conn = self._checkout()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError(str(exc)) from exc
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_info(self, table):
        """Return the column metadata of one of the PRD tables."""
        if table not in TABLES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


def init_database():
    """Create the user, book and user_book tables if they are missing."""
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
    log_system_event("database_init", f"schema verified at {db_manager.db_path}")
    return True


db_manager = DatabaseManager()

try:
    init_database()
except (DatabaseError, OSError) as _init_exc:
    log_error("init_database", str(_init_exc))
