"""SQLite database access: connection pool, transactions, schema creation and error handling."""

import functools
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                             DEFAULT_ADMIN_PASSWORD, FILE_PATHS, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised for database failures. Messages are safe to log, not to show raw to users."""


SCHEMA_STATEMENTS = (
    # Student / user table (PRD 3.1.1). IsAdmin: 0 regular user, 1 administrator.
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
    # Book table (PRD 3.1.2). NumStorage = total copies, NumCanBorrow = available copies,
    # NumBookinged = number of queued reservations.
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
        CHECK (NumCanBorrow <= NumStorage AND NumBookinged <= NumStorage)
    )
    """,
    # Circulation table (PRD 3.1.3). LoanId is a surrogate key so a user may hold two copies of
    # the same book (PRD 2.3 duplicate-borrow rule). BorrowState 1 = borrowed; a row with
    # BorrowState 0 and BookingState > 0 is a pending reservation (queue position).
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections, autocommit queries and explicit transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = []
        self._pool_path = None
        self._lock = threading.RLock()

    def _connect(self):
        try:
            conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None,
                                   check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot connect to database: {exc}") from exc

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            if self._pool:
                return self._pool.pop()
        return self._connect()

    def _release(self, conn, healthy=True):
        if conn is None:
            return
        if healthy:
            with self._lock:
                if self._pool_path == self.db_path and len(self._pool) < DB_POOL_SIZE:
                    self._pool.append(conn)
                    return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_pool_locked(self):
        while self._pool:
            conn = self._pool.pop()
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        """Close all pooled connections (used on shutdown and before restores)."""
        with self._lock:
            self._close_pool_locked()

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commit on success, roll back on error."""
        conn = self._acquire()
        healthy = True
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException as exc:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except sqlite3.Error:
                healthy = False
            if isinstance(exc, sqlite3.Error):
                raise DatabaseError(str(exc)) from exc
            raise
        finally:
            self._release(conn, healthy)

    def test_connection(self):
        """Open a fresh connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def fetch_rows(conn, sql, params=()):
    """Run a SELECT on an open transaction connection and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def renumber_reservation_queue(conn, book_id):
    """Re-assign consecutive queue positions (1, 2, 3, ...) to pending reservations of a book."""
    rows = fetch_rows(conn,
                      "SELECT LoanId FROM user_book WHERE BookId = ? AND BorrowState = 0 "
                      "AND BookingState > 0 ORDER BY BookingState, LoanId", (book_id,))
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE LoanId = ?",
                     (position, row["LoanId"]))


def db_safe(default=None):
    """Decorator: convert database failures into the given default value and log them.

    If default is callable it is called to produce a fresh value (e.g. list).
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (DatabaseError, sqlite3.Error) as exc:
                log_error(func.__name__, f"Database error: {exc}")
                return default() if callable(default) else default
        return wrapper
    return decorator


def init_database():
    """Create the user, book and user_book tables if missing and ensure a default administrator exists."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)))
                log_system_event("DEFAULT_ADMIN",
                                 f"created default administrator '{DEFAULT_ADMIN_ID}'; change its password")
    except DatabaseError as exc:
        log_error("init_database", str(exc))
        print(f"Database initialisation failed: {exc}")
        return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True


init_database()
