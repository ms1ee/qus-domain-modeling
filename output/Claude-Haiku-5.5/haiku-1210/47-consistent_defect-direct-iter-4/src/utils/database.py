"""SQLite access layer: connection pool, parameterised queries and transactions.

Notes on the schema (SQLite adaptation of the PRD tables):
- user_book uses an surrogate key ``LoanId`` so that one user can hold up to two
  copies of the same book (the PRD composite key would forbid that).
- BIT(1) status flags are stored as INTEGER 0/1.
"""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_FILE, DB_CONNECT_TIMEOUT
from utils.logger import log_error, log_system_event

FRIENDLY_DB_ERROR = "A database error occurred. Please try again later."


class DatabaseError(Exception):
    """A database failure carrying a user-friendly message."""


class BusinessRuleError(Exception):
    """A business rule was violated inside a transaction; the transaction is rolled back."""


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
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class Transaction:
    """Handle passed to code running inside ``DatabaseManager.transaction()``."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Connection pool and query helpers for the SQLite database."""

    POOL_SIZE = 5

    def __init__(self, db_path):
        self.db_path = db_path
        self.write_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._pool = None
        self._pool_path = None

    # ----- connection pool -------------------------------------------------
    def _open(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_CONNECT_TIMEOUT,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _get_pool(self):
        with self._state_lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool = queue.Queue(maxsize=self.POOL_SIZE)
                self._pool_path = self.db_path
            return self._pool, self._pool_path

    def _close_pool_locked(self):
        if self._pool is None:
            return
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

    def close_all(self):
        """Close every pooled connection (used before restore and at shutdown)."""
        with self._state_lock:
            self._close_pool_locked()

    @contextmanager
    def _connection(self):
        pool, path = self._get_pool()
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            try:
                conn = self._open(path)
            except (sqlite3.Error, OSError) as exc:
                log_error("db_connection", f"cannot open '{path}': {exc}")
                raise DatabaseError(
                    "Cannot connect to the database. Check the database file and its permissions."
                ) from exc
        try:
            yield conn
        finally:
            if conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            returned = False
            with self._state_lock:
                if self._pool is pool and not pool.full():
                    pool.put_nowait(conn)
                    returned = True
            if not returned:
                conn.close()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as a list of dicts keyed by column name."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE (auto-committed). Returns the affected row count.

        Do not call this inside ``transaction()``; use the Transaction object instead.
        """
        with self.write_lock:
            try:
                with self._connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    @contextmanager
    def transaction(self):
        """Run several statements atomically. Raise BusinessRuleError to roll back."""
        with self.write_lock:
            try:
                with self._connection() as conn:
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                        yield Transaction(conn)
                        conn.execute("COMMIT")
                    except BaseException:
                        if conn.in_transaction:
                            conn.execute("ROLLBACK")
                        raise
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(FRIENDLY_DB_ERROR) from exc

    def test_connection(self):
        """Open a new connection to ``db_path`` and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def initialize_schema(self):
        """Create the user, book and user_book tables if they are missing."""
        with self.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)


db_manager = DatabaseManager(DATABASE_FILE)


def init_database():
    """Create the PRD tables if needed. Returns True on success."""
    try:
        db_manager.initialize_schema()
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        return False


def describe_tables():
    """Return {table_name: [column info dicts]} for the PRD tables."""
    result = {}
    for table in ("user", "book", "user_book"):
        result[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
    return result


init_database()
