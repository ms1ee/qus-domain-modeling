"""SQLite access layer: connection pool, parameterized queries and transactions."""
import contextlib
import os
import queue
import re
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database failure whose message is safe to show to users."""


class BusinessRuleError(Exception):
    """A business rule was violated inside a transaction; the transaction is rolled back."""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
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
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId);
"""

_TABLE_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


class DatabaseManager:
    """Thread-safe SQLite manager with a simple connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._pool = None
        self._pool_path = None

    # ----- connection handling -------------------------------------------
    def _create_connection(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _drain(pool):
        while True:
            try:
                conn = pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._drain(self._pool)
                self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
                self._pool_path = self.db_path
            pool, path = self._pool, self._pool_path
        try:
            return pool.get_nowait(), pool
        except queue.Empty:
            return self._create_connection(path), pool

    def _release(self, conn, pool):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            with self._pool_lock:
                current = pool is self._pool
            if current:
                pool.put_nowait(conn)
                return
        except (sqlite3.Error, queue.Full):
            pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def _connection(self):
        conn, pool = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, pool)

    @staticmethod
    def _safe_rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public API ----------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        try:
            with self._connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("Database query failed. Please try again.") from exc

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE (auto-committed). Returns affected row count."""
        with self._write_lock:
            try:
                with self._connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
            except (sqlite3.Error, OSError) as exc:
                log_error("DB_UPDATE", f"{exc} | sql={sql}")
                raise DatabaseError("Database update failed. No changes were saved.") from exc

    def executescript(self, script):
        with self._write_lock:
            try:
                with self._connection() as conn:
                    conn.executescript(script)
            except (sqlite3.Error, OSError) as exc:
                log_error("DB_SCRIPT", str(exc))
                raise DatabaseError("Database script execution failed.") from exc

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT; rolls back on any exception."""
        with self._write_lock:
            try:
                with self._connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        yield conn
                    except BaseException:
                        self._safe_rollback(conn)
                        raise
                    try:
                        conn.execute("COMMIT")
                    except sqlite3.Error:
                        self._safe_rollback(conn)
                        raise
            except (sqlite3.Error, OSError) as exc:
                log_error("DB_TRANSACTION", str(exc))
                raise DatabaseError("The operation failed and was rolled back. Please try again.") from exc

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = self._create_connection(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


def describe_table(table):
    """Return PRAGMA table_info rows for a table as a list of dicts."""
    if not _TABLE_NAME.fullmatch(table):
        raise ValueError("Invalid table name.")
    return db_manager.execute_query(f"PRAGMA table_info({table})")


def reindex_reservation_queue(conn, book_id):
    """Renumber the reservation queue of a book as 1..n (called inside a transaction)."""
    rows = conn.execute(
        "SELECT RecordId FROM user_book WHERE BookId = ? AND BorrowState = 0 AND BookingState > 0 "
        "ORDER BY BookingState, RecordId",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute(
            "UPDATE user_book SET BookingState = ?, UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = ?",
            (position, row["RecordId"]),
        )


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
    if rows:
        return
    db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    print(f"Default administrator account created: ID '{DEFAULT_ADMIN_ID}'. Change its password after first login.")
    log_system_event("DB_INIT", "default administrator created")


def init_database():
    """Create the PRD tables if they are missing. Returns True on success."""
    try:
        db_manager.executescript(SCHEMA_SQL)
        _ensure_default_admin()
        log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("DB_INIT", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


db_manager = DatabaseManager()

# Importing this module creates the tables if they are missing.
init_database()
