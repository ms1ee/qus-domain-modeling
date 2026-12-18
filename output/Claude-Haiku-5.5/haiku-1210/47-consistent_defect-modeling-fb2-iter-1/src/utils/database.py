"""SQLite database access layer.

Provides a connection pool, transaction helpers and schema initialisation.
Importing this module creates the PRD tables (user, book, user_book) if they are missing.
"""
import contextlib
import copy
import functools
import queue
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = [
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


def db_safe(default):
    """Decorator converting sqlite3 errors into a safe default return value."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except sqlite3.Error as exc:
                log_error(func.__qualname__, str(exc))
                return copy.deepcopy(default)
        return wrapper
    return decorator


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DBManager:
    """Manages a pool of SQLite connections, queries, updates and transactions."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.RLock()

    def set_db_path(self, db_path):
        with self._lock:
            self.db_path = db_path
        self.close_all()

    def _open(self, path):
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        path = self.db_path
        while True:
            try:
                conn, conn_path = self._pool.get_nowait()
            except queue.Empty:
                break
            if conn_path == path:
                return conn, path
            conn.close()
        return self._open(path), path

    def _release(self, conn, path):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            conn.close()
            return
        if path == self.db_path and not self._pool.full():
            try:
                self._pool.put_nowait((conn, path))
                return
            except queue.Full:
                pass
        conn.close()

    def close_all(self):
        while True:
            try:
                conn, _ = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextlib.contextmanager
    def connection(self):
        conn, path = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, path)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on any error."""
        conn, path = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            self._release(conn, path)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        with self.connection() as conn:
            try:
                rows = conn.execute(sql, tuple(params)).fetchall()
            except sqlite3.Error as exc:
                log_error("database_query", str(exc))
                raise
            return [dict(row) for row in rows]

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed) and return the row count."""
        with self.connection() as conn:
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("database_update", str(exc))
                raise

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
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


db_manager = DBManager()


def init_database():
    """Create the PRD tables if missing and ensure a default administrator exists."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except sqlite3.Error as exc:
        log_error("database_init", str(exc))
        return False


def print_database_status():
    """Print connection status, table availability and table structures."""
    print("=== Database Status ===")
    print(f"Mode: SQLite | File: {db_manager.db_path}")
    if db_manager.test_connection():
        print("Connection: OK")
    else:
        print("Connection: FAILED - the database could not be opened. Check the data directory.")
        return
    for table in ("user", "book", "user_book"):
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"Table '{table}': available, {count} record(s)")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                flag = " PRIMARY KEY" if column["pk"] else ""
                print(f"    - {column['name']} {column['type']}{flag}")
        except sqlite3.Error:
            print(f"Table '{table}': unavailable")
    try:
        default_hash = encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)
        rows = db_manager.execute_query(
            "SELECT 1 AS ok FROM user WHERE StudentId = ? AND Password = ?",
            (DEFAULT_ADMIN_ID, default_hash),
        )
        if rows:
            print("WARNING: the default administrator account still uses the default password. "
                  "Please change it after logging in.")
    except sqlite3.Error:
        pass
    print("=======================")


init_database()
