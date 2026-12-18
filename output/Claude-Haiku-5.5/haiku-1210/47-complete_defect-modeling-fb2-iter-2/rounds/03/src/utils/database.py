"""SQLite data access: connection pool, transactions and schema initialisation.

Column types follow the PRD. SQLite has no BIT type, so BorrowState is stored
as INT (0 = returned, 1 = borrowed).
"""
import functools
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_CONNECTION_TIMEOUT, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. The operation was not completed; please try again."
DB_CONNECT_MESSAGE = "Cannot connect to the database. Check the database file and its permissions."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(10) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book (StudentId)",
)


class DatabaseError(Exception):
    """Database failure. The message is safe to show to users."""


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, pool_size=5):
        self.db_path = FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection handling -------------------------------------------
    def _new_connection(self, path):
        conn = sqlite3.connect(path, timeout=DB_CONNECTION_TIMEOUT,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                path = self.db_path
        return self._new_connection(path)

    def _release(self, conn, path):
        with self._pool_lock:
            if path == self.db_path and self._pool_path == path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextmanager
    def _connection(self):
        path = self.db_path
        try:
            conn = self._acquire()
        except sqlite3.Error as exc:
            log_error("connect", str(exc))
            raise DatabaseError(DB_CONNECT_MESSAGE) from exc
        try:
            yield conn
        finally:
            self._release(conn, path)

    @staticmethod
    def _raise(operation, exc):
        log_error(operation, str(exc))
        raise DatabaseError(DB_ERROR_MESSAGE) from exc

    # ----- public API ----------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        with self._connection() as conn:
            try:
                rows = conn.execute(sql, tuple(params)).fetchall()
            except sqlite3.Error as exc:
                self._raise("execute_query", exc)
        return [dict(row) for row in rows]

    def execute_scalar(self, sql, params=()):
        """Run a query and return the first column of the first row (or None)."""
        with self._connection() as conn:
            try:
                row = conn.execute(sql, tuple(params)).fetchone()
            except sqlite3.Error as exc:
                self._raise("execute_scalar", exc)
        return row[0] if row is not None else None

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        with self._write_lock:
            with self._connection() as conn:
                try:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
                except sqlite3.Error as exc:
                    self._raise("execute_update", exc)

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (ROLLBACK on error)."""
        with self._write_lock:
            with self._connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    self._raise("begin", exc)
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException as exc:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    if isinstance(exc, sqlite3.Error):
                        self._raise("transaction", exc)
                    raise

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._drain_pool()
            self._pool_path = None

    def describe_schema(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}


db_manager = DatabaseManager()


def db_failure():
    """Fallback result for service methods that return (bool, message)."""
    return False, DB_ERROR_MESSAGE


def guarded(fallback):
    """Decorator: convert database/file errors into the fallback result.

    `fallback` is a zero-argument callable producing the value returned on failure.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (DatabaseError, sqlite3.Error, OSError) as exc:
                log_error(func.__qualname__, str(exc))
                return fallback()
        return wrapper
    return decorator


def _ensure_default_admin():
    if db_manager.execute_scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") > 0:
        return
    created = db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        ("admin", "Administrator", encryptor.md5_hash("admin123")),
    )
    if not created:
        db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = 'admin'")
    log_system_event("DEFAULT_ADMIN", "No administrator existed; default account 'admin' ensured.")


@guarded(lambda: False)
def init_database():
    """Create the PRD tables when missing and ensure a default administrator exists."""
    for statement in SCHEMA_STATEMENTS:
        db_manager.execute_update(statement)
    _ensure_default_admin()
    log_system_event("DB_INIT", f"Schema ready at {db_manager.db_path}")
    return True


try:
    init_database()
except Exception:  # initialisation errors are logged; import must not crash
    pass
