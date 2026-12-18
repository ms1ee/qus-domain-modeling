"""SQLite database access: connection pooling, parameterised queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later. Details were written to the system log."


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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
)


def fetch_all(conn, sql, params=()) -> list:
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a SELECT on an open connection and return one dict or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class _Pool:
    """A simple bounded pool of SQLite connections for one database file."""

    def __init__(self, path, size):
        self.path = path
        self.size = size
        self.created = 0
        self.lock = threading.Lock()
        self.idle = queue.Queue()


class DatabaseManager:
    """Central access point for the database."""

    def __init__(self):
        self.db_path = FILE_PATHS["db_file"]
        self._pool = None
        self._pool_lock = threading.Lock()

    def _connect(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        # isolation_level=None -> autocommit; explicit BEGIN/COMMIT is used for transactions
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _current_pool(self) -> _Pool:
        with self._pool_lock:
            if self._pool is None or self._pool.path != self.db_path:
                self._close_pool_locked()
                self._pool = _Pool(self.db_path, DB_POOL_SIZE)
            return self._pool

    def _close_pool_locked(self):
        if self._pool is None:
            return
        while True:
            try:
                conn = self._pool.idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._pool = None

    def close_all(self) -> None:
        """Close all idle pooled connections."""
        with self._pool_lock:
            self._close_pool_locked()

    @contextlib.contextmanager
    def _checkout(self):
        """Borrow a connection from the pool and return it afterwards."""
        pool = self._current_pool()
        conn = None
        try:
            try:
                conn = pool.idle.get_nowait()
            except queue.Empty:
                with pool.lock:
                    can_create = pool.created < pool.size
                    if can_create:
                        pool.created += 1
                if can_create:
                    try:
                        conn = self._connect(pool.path)
                    except Exception:
                        with pool.lock:
                            pool.created -= 1
                        raise
                else:
                    conn = pool.idle.get(timeout=30)
            yield conn
        finally:
            if conn is not None:
                pool.idle.put(conn)

    def _handle_error(self, operation, sql, exc):
        log_error(operation, f"{exc} | sql: {sql}")
        raise DatabaseError(str(exc)) from exc

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT with '?' placeholders and return a list of dicts keyed by column name."""
        try:
            with self._checkout() as conn:
                return fetch_all(conn, sql, params)
        except Exception as exc:
            self._handle_error("query", sql, exc)

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns affected row count."""
        try:
            with self._checkout() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except Exception as exc:
            self._handle_error("update", sql, exc)

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically. Yields a raw connection; use fetch_all/fetch_one."""
        with self._checkout() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            else:
                conn.execute("COMMIT")

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except Exception as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database() -> bool:
    """Create the user, book and user_book tables if missing and ensure a default administrator exists."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = fetch_one(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")["total"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("database_init", "Default administrator account ensured")
        return True
    except Exception as exc:
        log_error("database_init", str(exc))
        print("Warning: database initialisation failed. Check logs/system.log for details.")
        return False


init_database()
