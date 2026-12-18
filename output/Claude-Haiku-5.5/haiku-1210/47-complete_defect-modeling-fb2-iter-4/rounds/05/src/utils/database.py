"""SQLite access layer: connection pooling, transactions, and schema setup."""
import atexit
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_CONNECT_TIMEOUT, FILE_PATHS, POOL_SIZE
from utils.logger import log_error, log_system_event


class BusinessRuleError(Exception):
    """Raised inside a transaction to roll it back when a business rule fails."""


ACTIVE_LOAN_CONDITION = "BorrowState = 1"
ACTIVE_RESERVATION_CONDITION = "BorrowState = 0 AND ReturnTime IS NULL AND BookingState > 0"

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumStorage >= 0),
    CHECK (NumCanBorrow BETWEEN 0 AND NumStorage),
    CHECK (NumBookinged BETWEEN 0 AND NumStorage)
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
)
"""

INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]

SCHEMA_STATEMENTS = [USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL] + INDEX_SQL


class DatabaseManager:
    """Thread-safe SQLite connection pool with ACID transactions."""

    def __init__(self, db_path=None, pool_size=POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    def _connect(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_CONNECT_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def set_db_path(self, path):
        """Switch to another database file, closing pooled connections first."""
        self.close_all()
        self.db_path = path

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._connect()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def execute_query(self, sql, params=()):
        """Run a SELECT-style statement. Returns a list of dicts (empty on error)."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("QUERY", f"{exc} | {sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a single write statement (autocommit). Returns rowcount, or -1 on error."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("UPDATE", f"{exc} | {sql}")
            return -1
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT. Rolls back on any exception."""
        conn = self._acquire()
        try:
            with self._write_lock:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except BaseException as exc:
                    self._rollback(conn)
                    if not isinstance(exc, BusinessRuleError):
                        log_error("TRANSACTION", f"{type(exc).__name__}: {exc}")
                    raise
        finally:
            self._release(conn)


def fetch_all(conn, sql, params=()):
    """Run a query inside an open transaction and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query inside an open transaction and return the first row as a dict, or None."""
    rows = fetch_all(conn, sql, params)
    return rows[0] if rows else None


def init_database():
    """Create the user, book, and user_book tables if they are missing."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("DB_INIT", "Schema verified: tables user, book, user_book.")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("DB_INIT", str(exc))
        return False


db_manager = DatabaseManager()
atexit.register(db_manager.close_all)
init_database()
