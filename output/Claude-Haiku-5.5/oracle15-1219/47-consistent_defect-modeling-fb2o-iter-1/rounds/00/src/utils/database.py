"""SQLite database access: connection pool, transactions and schema creation."""
import contextlib
import functools
import queue
import re
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class DatabaseError(Exception):
    """Raised when a database operation fails."""


USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(30) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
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
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId VARCHAR(30) NOT NULL REFERENCES user (StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book (BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState);
"""


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._pool = None
        self._pool_path = None

    def _connect(self, path):
        try:
            conn = sqlite3.connect(path, timeout=DB_TIMEOUT, check_same_thread=False,
                                   isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot connect to database: {exc}") from exc

    def _close_pool_locked(self):
        if self._pool is None:
            return
        while True:
            try:
                self._pool.get_nowait().close()
            except queue.Empty:
                break
            except sqlite3.Error:
                pass
        self._pool = None

    def _get_pool(self, path):
        with self._lock:
            if self._pool is None or self._pool_path != path:
                self._close_pool_locked()
                self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
                self._pool_path = path
            return self._pool

    def _release(self, path, conn):
        with self._lock:
            if self._pool is not None and self._pool_path == path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def connection(self):
        """Yield a pooled connection and return it to the pool afterwards."""
        path = self.db_path
        pool = self._get_pool(path)
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            conn = self._connect(path)
        try:
            yield conn
        finally:
            self._release(path, conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an immediate transaction (commit or rollback)."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                self._rollback(conn)
                if isinstance(exc, sqlite3.Error):
                    raise DatabaseError(str(exc)) from exc
                raise

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dicts."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run a single data-modifying statement (auto-committed)."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
        except sqlite3.Error as exc:
            raise DatabaseError(str(exc)) from exc

    def get_table_structure(self, table_name):
        """Return column information for a table as a list of dicts."""
        if not re.fullmatch(r"[A-Za-z_]+", table_name):
            raise DatabaseError("Invalid table name.")
        rows = self.execute_query(f"PRAGMA table_info({table_name})")
        return [{"name": r["name"], "type": r["type"], "notnull": r["notnull"], "pk": r["pk"]}
                for r in rows]

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            self._close_pool_locked()


def db_safe(kind="none"):
    """Decorator converting DatabaseError into a friendly fallback result.

    kind="msg"  -> (False, message)
    kind="list" -> []
    kind="none" -> None
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except DatabaseError as exc:
                log_error(func.__qualname__, str(exc))
                if kind == "msg":
                    return False, DB_ERROR_MESSAGE
                if kind == "list":
                    return []
                return None
        return wrapper
    return decorator


db_manager = DatabaseManager()


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and rows[0]["c"] == 0:
        db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
            "VALUES (?, ?, ?, ?, ?)",
            ("admin", "Administrator", encryptor.md5_hash("admin123"), 1, None))
        db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = 'admin'")
        log_system_event("DEFAULT_ADMIN", "Default administrator account ensured")


def init_database():
    """Create the user, book and user_book tables if they are missing."""
    try:
        with db_manager.connection() as conn:
            conn.executescript(USER_TABLE_SQL + BOOK_TABLE_SQL + USER_BOOK_TABLE_SQL + INDEX_SQL)
        _ensure_default_admin()
        log_system_event("DB_INIT", f"Database ready at {db_manager.db_path}")
        return True
    except (sqlite3.Error, DatabaseError) as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


init_database()
