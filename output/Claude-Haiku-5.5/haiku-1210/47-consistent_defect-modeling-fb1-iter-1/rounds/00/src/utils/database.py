"""SQLite database access layer: connection pool, transactions, schema and helpers."""
import contextlib
import functools
import queue
import sqlite3
import threading

from config.settings import (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, POOL_SIZE,
                             SQLITE_DB_PATH, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

ensure_directories()

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class DatabaseError(Exception):
    """Raised when a database operation fails."""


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
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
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


class DatabaseManager:
    """Pooled SQLite connections with explicit transactions."""

    def __init__(self, db_path=SQLITE_DB_PATH, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.LifoQueue()
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._created = 0

    def set_db_path(self, db_path):
        if db_path == self.db_path:
            return
        self.close_all()
        self.db_path = db_path

    def _open_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._pool_lock:
            if self._created < self.pool_size:
                conn = self._open_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=10)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def _release(self, conn):
        self._pool.put(conn)

    def close_all(self):
        """Close every pooled connection (used before restores and at shutdown)."""
        with self._pool_lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._created = 0

    @contextlib.contextmanager
    def connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside one atomic write transaction. Commits on success, rolls back on error."""
        with self._write_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error:
                    self._rollback(conn)
                    raise

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in its own transaction; returns the affected row count."""
        try:
            with self.transaction() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            raise DatabaseError(str(exc)) from exc

    def test_connection(self):
        """Open a brand-new connection to the current database file and run a trivial query."""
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


db_manager = DatabaseManager()


def fetch_all(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row else None


def fetch_scalar(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row is not None else 0


def safe_db(fallback_factory):
    """Decorator: convert database/file errors into the value returned by fallback_factory()."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (sqlite3.Error, DatabaseError, OSError) as exc:
                log_error(func.__qualname__, str(exc))
                return fallback_factory()
        return wrapper
    return decorator


def describe_tables(table_names=("user", "book", "user_book")):
    """Return {table: [column info dicts]} using PRAGMA table_info."""
    description = {}
    with db_manager.connection() as conn:
        for name in table_names:
            rows = conn.execute(f"PRAGMA table_info({name})").fetchall()
            description[name] = [dict(row) for row in rows]
    return description


def init_database():
    """Create the PRD tables if missing and make sure an administrator account exists."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = fetch_scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
            created_admin = False
            if admins == 0:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                created_admin = True
        log_system_event("DB_INIT", f"Schema verified; default admin created={created_admin}")
        return True
    except (sqlite3.Error, DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        return False


init_database()
