"""SQLite database access: connection pool, queries, updates and transactions."""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails in a recoverable way."""


TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BorrowState, BookingState)",
]


class ConnectionPool:
    """A simple bounded pool of SQLite connections."""

    def __init__(self, path, size):
        self.path = path
        self.size = size
        self._idle = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def _open(self):
        conn = sqlite3.connect(
            self.path,
            timeout=settings.DB_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                conn = self._open()
                self._created += 1
                return conn
        return self._idle.get(timeout=settings.DB_TIMEOUT)

    def release(self, conn):
        if conn is not None:
            self._idle.put(conn)

    def close_all(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0


def _safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Central database access point used by all services."""

    def __init__(self):
        self.db_path = settings.DB_PATH
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                self._pool = ConnectionPool(self.db_path, settings.POOL_SIZE)
                self._pool_path = self.db_path
            return self._pool

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and return it when done."""
        pool = self._get_pool()
        try:
            conn = pool.acquire()
        except queue.Empty as exc:
            log_error("connection", "connection pool exhausted")
            raise DatabaseError("The database is busy. Please try again shortly.") from exc
        except sqlite3.Error as exc:
            log_error("connection", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the database configuration.") from exc
        try:
            yield conn
        finally:
            pool.release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", str(exc))
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and return the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.IntegrityError as exc:
            log_error("update", str(exc))
            raise DatabaseError("Data integrity constraint violated; the change was not saved.") from exc
        except sqlite3.Error as exc:
            log_error("update", str(exc))
            raise DatabaseError("A database error occurred while saving data.") from exc

    @contextmanager
    def transaction(self):
        """Run a block inside an immediate (write-locked) transaction."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError("Could not start a transaction; the database may be busy.") from exc
            try:
                yield conn
            except BaseException as exc:
                _safe_rollback(conn)
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError("The operation failed and was rolled back.") from exc
                raise
            else:
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    _safe_rollback(conn)
                    log_error("transaction_commit", str(exc))
                    raise DatabaseError("The operation could not be committed and was rolled back.") from exc

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("connection_test", str(exc))
            return False

    def close_all(self):
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the user, book and user_book tables if missing and report status."""
    counts = {}
    try:
        os.makedirs(os.path.dirname(db_manager.db_path) or ".", exist_ok=True)
        with db_manager.connection() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        for table in TABLE_NAMES:
            rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
            counts[table] = rows[0]["cnt"]
    except (OSError, DatabaseError, sqlite3.Error) as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[DB] Connection FAILED: {exc}")
        return False

    if verbose:
        print(f"[DB] Connection OK (SQLite file: {db_manager.db_path})")
        for table in TABLE_NAMES:
            print(f"[DB] Table '{table}' accessible, {counts[table]} row(s)")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                print(
                    f"       {column['name']:<14} {str(column['type']):<14} "
                    f"pk={column['pk']} notnull={column['notnull']} default={column['dflt_value']}"
                )
    log_system_event("database", "database initialized")
    return True


init_database(verbose=False)
