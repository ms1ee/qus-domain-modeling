"""SQLite access layer: connection pool, parameterised queries and transactions."""
from __future__ import annotations

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import FILE_PATHS, DB_POOL_SIZE
from utils.logger import log_error


class DatabaseError(Exception):
    """Raised when a transactional database operation fails."""


DB_ERRORS = (DatabaseError, sqlite3.Error, OSError)
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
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
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
       FOR EACH ROW BEGIN
           UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
       END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
       FOR EACH ROW BEGIN
           UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
       END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
       FOR EACH ROW BEGIN
           UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = NEW.RecordId;
       END""",
]


def fetch_one(conn, sql, params=()):
    """Run a query on an open transaction connection and return one dict or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    """Connection pool and query helpers. Uses '?' placeholders for parameters."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None
        self._lock = threading.RLock()

    @staticmethod
    def _create_connection(path):
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        """Return (connection, path) from the pool, creating one when needed."""
        path = self.db_path
        with self._lock:
            if self._pool_path != path:
                self.close_all()
                self._pool_path = path
            try:
                return self._pool.get_nowait(), path
            except queue.Empty:
                pass
        return self._create_connection(path), path

    def _release(self, conn, path):
        with self._lock:
            if path == self._pool_path and not self._pool.full():
                self._pool.put_nowait(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._pool_path = None

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn, path = None, None
        try:
            conn, path = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except DB_ERRORS as exc:
            log_error("query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn, path)

    def execute_update(self, sql, params=()) -> bool:
        """Run a single INSERT/UPDATE/DELETE statement. Returns True on success."""
        conn, path = None, None
        try:
            conn, path = self._acquire()
            conn.execute(sql, tuple(params))
            return True
        except DB_ERRORS as exc:
            log_error("update", f"{exc} | SQL: {sql}")
            return False
        finally:
            if conn is not None:
                self._release(conn, path)

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (ROLLBACK on error).

        Raises DatabaseError when SQLite reports an error.
        """
        conn, path = None, None
        try:
            conn, path = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            if conn is not None:
                self._safe_rollback(conn)
            log_error("transaction", str(exc))
            raise DatabaseError(f"Database transaction failed: {exc}") from exc
        except BaseException:
            if conn is not None:
                self._safe_rollback(conn)
            raise
        finally:
            if conn is not None:
                self._release(conn, path)

    def test_connection(self) -> bool:
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            log_error("connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_schema(self) -> bool:
        """Create the user, book and user_book tables if they are missing."""
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except DB_ERRORS as exc:
            log_error("schema", str(exc))
            return False

    def check_tables(self) -> dict:
        status = {}
        for table in TABLE_NAMES:
            rows = self.execute_query(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
            )
            status[table] = bool(rows)
        return status

    def get_table_structure(self, table) -> list:
        if table not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database(verbose=True) -> bool:
    """Check the connection, create missing tables and report the structure."""
    if verbose:
        print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"Database connection failed for '{db_manager.db_path}'. "
              "Check the file location and permissions (see logs/system.log).")
        return False
    if not db_manager.create_schema():
        print("Failed to create database tables. See logs/system.log for details.")
        return False
    status = db_manager.check_tables()
    if verbose:
        print(f"Connected to SQLite database: {db_manager.db_path}")
        for table, ok in status.items():
            print(f"  Table '{table}': {'OK' if ok else 'MISSING'}")
            if ok:
                for column in db_manager.get_table_structure(table):
                    pk = " PRIMARY KEY" if column.get("pk") else ""
                    print(f"      {column['name']} {column['type']}{pk}")
    return all(status.values())


def _bootstrap_schema() -> None:
    """Create PRD tables when this module is imported; never crash on import."""
    try:
        db_manager.create_schema()
    except Exception as exc:  # pragma: no cover - defensive
        log_error("bootstrap", str(exc))


_bootstrap_schema()
