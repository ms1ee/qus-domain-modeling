"""SQLite data access layer: connection pool, parameterised queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERRORS = (sqlite3.Error, OSError)
DB_FAIL_MESSAGE = "A database error occurred. Please try again later."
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_state ON user_book (BorrowState, BookingState)",
)


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterised query helpers."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.Lock()
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_path = self.db_path
        self.last_error = None

    @staticmethod
    def _open(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool_locked(self):
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        path = self.db_path
        with self._lock:
            if self._pool_path != path:
                self._close_pool_locked()
                self._pool_path = path
        while True:
            try:
                pooled_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if pooled_path == path:
                return path, conn
            conn.close()
        return path, self._open(path)

    def _release(self, path, conn):
        keep = False
        with self._lock:
            if path == self._pool_path and not self._pool.full():
                try:
                    self._pool.put_nowait((path, conn))
                    keep = True
                except queue.Full:
                    keep = False
        if not keep:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        with self._lock:
            self._close_pool_locked()

    def record_error(self, operation, exc, sql=""):
        self.last_error = str(exc)
        log_error(operation, f"{exc} | sql={' '.join(sql.split())[:120]}")

    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as dicts. Returns [] on failure."""
        try:
            path, conn = self._acquire()
        except DB_ERRORS as exc:
            self.record_error("query", exc, sql)
            return []
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except DB_ERRORS as exc:
            self.record_error("query", exc, sql)
            return []
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run INSERT/UPDATE/DELETE. Returns affected row count, or -1 on failure."""
        try:
            path, conn = self._acquire()
        except DB_ERRORS as exc:
            self.record_error("update", exc, sql)
            return -1
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except DB_ERRORS as exc:
            self.record_error("update", exc, sql)
            return -1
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
        """Atomic write transaction. Commits on success, rolls back on any exception."""
        path, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
        finally:
            self._release(path, conn)

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        try:
            conn = self._open(self.db_path)
        except DB_ERRORS as exc:
            self.record_error("connection", exc)
            return False
        try:
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            self.record_error("connection", exc)
            return False
        finally:
            conn.close()

    def get_table_info(self, table):
        if table not in TABLE_NAMES:
            return []
        rows = self.execute_query(f"PRAGMA table_info({table})")
        return [{"name": r["name"], "type": r["type"], "notnull": r["notnull"], "pk": r["pk"]}
                for r in rows]


db_manager = DatabaseManager()


def init_database():
    """Create the PRD tables (user, book, user_book) if missing. Returns True on success."""
    try:
        admin_created = False
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
            has_admin = fetch_one(conn, "SELECT 1 AS found FROM user WHERE IsAdmin = 1 LIMIT 1")
            id_taken = fetch_one(conn, "SELECT 1 AS found FROM user WHERE StudentId = ?",
                                 (DEFAULT_ADMIN_ID,))
            if has_admin is None and id_taken is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                admin_created = True
        if admin_created:
            log_system_event("init", f"default administrator '{DEFAULT_ADMIN_ID}' created")
        return True
    except DB_ERRORS as exc:
        db_manager.record_error("init_database", exc)
        return False


def describe_database():
    """Return connection status and table structure for display."""
    connected = db_manager.test_connection()
    tables = {}
    if connected:
        for name in TABLE_NAMES:
            tables[name] = db_manager.get_table_info(name)
    return {"db_path": db_manager.db_path, "connected": connected, "tables": tables}


try:
    init_database()
except Exception as _exc:  # pragma: no cover - defensive, init_database already handles DB errors
    log_error("init_database", str(_exc))
