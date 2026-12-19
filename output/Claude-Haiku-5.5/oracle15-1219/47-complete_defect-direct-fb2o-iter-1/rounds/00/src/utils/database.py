"""SQLite database access layer: connection pool, parameterized queries and transactions."""

import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import FILE_PATHS, DB_POOL_SIZE, DB_BUSY_TIMEOUT_SECONDS, ensure_directories
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")
DB_ERROR_MESSAGE = "A database error occurred. Please try again later."

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS "user" (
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
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES "user"(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class BusinessError(Exception):
    """A business rule was violated; the surrounding transaction is rolled back."""


class DatabaseManager:
    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_path = db_path
        self._state_lock = threading.RLock()
        self._write_lock = threading.RLock()

    # ----- configuration -----
    def set_database_path(self, path):
        with self._state_lock:
            self.close_all()
            self.db_path = path
            self._pool_path = path

    # ----- connection pool -----
    def _new_connection(self, path):
        conn = sqlite3.connect(path, timeout=DB_BUSY_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._state_lock:
            path = self.db_path
            if self._pool_path != path:
                self._drain_pool()
                self._pool_path = path
        try:
            cached_path, conn = self._pool.get_nowait()
            if cached_path == path:
                return path, conn
            conn.close()
        except queue.Empty:
            pass
        return path, self._new_connection(path)

    def _release(self, path, conn):
        with self._state_lock:
            current = self.db_path
        if path == current:
            try:
                self._pool.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        with self._state_lock:
            self._drain_pool()

    @contextmanager
    def connection(self):
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    # ----- public API -----
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        with self.connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (autocommit). Returns affected row count."""
        with self.connection() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def run_transaction(self, work):
        """Run work(conn) inside BEGIN IMMEDIATE ... COMMIT. Rolls back on any exception."""
        with self._write_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    result = work(conn)
                    conn.execute("COMMIT")
                except BaseException:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    raise
                return result

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_BUSY_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(FILE_PATHS["database"])


def run_business_transaction(work):
    """Run work(conn) in a transaction. Returns (success, message)."""
    try:
        return True, db_manager.run_transaction(work)
    except BusinessError as exc:
        return False, str(exc)
    except sqlite3.Error as exc:
        log_error("DB_TRANSACTION", str(exc))
        return False, DB_ERROR_MESSAGE


def _create_tables(conn):
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)


def ensure_schema():
    """Create the user, book and user_book tables if they are missing."""
    db_manager.run_transaction(_create_tables)


def init_database():
    """Check the connection, create missing tables and print the table structures."""
    print("=== Database initialization ===")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection status: FAILED - cannot open the database. Check the path and permissions.")
        log_error("DB_INIT", "Connection failed")
        return False
    print("Connection status: OK")
    try:
        ensure_schema()
        for table in TABLE_NAMES:
            columns = db_manager.execute_query(f'PRAGMA table_info("{table}")')
            if not columns:
                print(f"Table '{table}': MISSING")
                return False
            print(f"Table '{table}' structure:")
            for col in columns:
                pk = " PRIMARY KEY" if col["pk"] else ""
                print(f"  - {col['name']} {col['type']}{pk}")
    except sqlite3.Error as exc:
        print(f"Database error during initialization: {exc}")
        log_error("DB_INIT", str(exc))
        return False
    log_system_event("DB_INIT", "Database initialized successfully")
    print("Database initialized successfully.")
    return True


def _bootstrap():
    try:
        ensure_directories()
        ensure_schema()
    except Exception as exc:  # import must not crash the program
        log_error("DB_BOOTSTRAP", str(exc))
        print(f"Warning: database schema could not be created automatically ({exc}).")


_bootstrap()
