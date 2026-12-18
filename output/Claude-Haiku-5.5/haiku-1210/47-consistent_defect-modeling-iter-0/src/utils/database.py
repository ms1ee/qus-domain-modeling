"""SQLite database layer: connection pool, transactions, schema setup.

Note: user_book uses an AUTOINCREMENT RecordId as its row key so that a user can
hold up to two concurrent loans of the same book (the PRD allows two copies per user),
while still exposing StudentId, BookId, BorrowTime, ReturnTime, BorrowState and
BookingState exactly as specified.
"""
from __future__ import annotations

import queue
import sqlite3
import threading
from contextlib import contextmanager
from typing import Any, Iterator

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

GENERIC_DB_ERROR = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""

    def __init__(self, message: str = GENERIC_DB_ERROR) -> None:
        super().__init__(message)


class BusinessRuleError(Exception):
    """A business rule was violated inside a transaction (causes rollback)."""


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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, db_path: str, size: int = DB_POOL_SIZE) -> None:
        self.db_path = db_path
        self.size = size
        self._queue: queue.Queue = queue.Queue(maxsize=size)
        self._created = 0
        self._lock = threading.Lock()

    def _new_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                conn = self._new_connection()
                self._created += 1
                return conn
        return self._queue.get(timeout=DB_TIMEOUT_SECONDS)

    def release(self, conn: sqlite3.Connection) -> None:
        try:
            self._queue.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self) -> None:
        while True:
            try:
                conn = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0


class Transaction:
    """Handle passed to code running inside DatabaseManager.transaction()."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def query(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        return [dict(row) for row in self._conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql: str, params: tuple | list = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def update(self, sql: str, params: tuple | list = ()) -> int:
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Executes parameterised SQL through a connection pool."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._pool = ConnectionPool(db_path)
        self._write_lock = threading.RLock()

    def _acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.acquire()
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError() from exc

    def execute_query(self, sql: str, params: tuple | list = ()) -> list[dict[str, Any]]:
        """Run a SELECT statement and return rows as dictionaries."""
        conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError() from exc
        finally:
            self._pool.release(conn)

    def execute_update(self, sql: str, params: tuple | list = ()) -> int:
        """Run a single write statement in its own transaction. Returns rowcount."""
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError() from exc
            finally:
                self._pool.release(conn)

    @contextmanager
    def transaction(self) -> Iterator[Transaction]:
        """Atomic transaction. Commits on success, rolls back on any exception."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield Transaction(conn)
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("transaction", str(exc))
                raise DatabaseError() from exc
            except BaseException:
                conn.rollback()
                raise
            finally:
                self._pool.release(conn)

    def test_connection(self) -> bool:
        """Open a fresh connection to the database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def reconnect(self) -> bool:
        """Drop pooled connections (e.g. after a restore) and test the connection."""
        with self._write_lock:
            self._pool.close_all()
        return self.test_connection()

    def get_table_info(self, table: str) -> list[dict[str, Any]]:
        if table not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


ensure_directories()
db_manager = DatabaseManager(FILE_PATHS["database"])


def init_database(verbose: bool = True) -> bool:
    """Create the PRD tables if missing, ensure the default admin exists and report status."""
    ensure_directories()
    if verbose:
        print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("[ERROR] Could not connect to the database. Check the data directory and file permissions.")
        return False
    try:
        with db_manager.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
        existing = db_manager.execute_query(
            "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
        )
        if not existing:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("DB_INIT", "default administrator account created")
            if verbose:
                print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                      f"password '{DEFAULT_ADMIN_PASSWORD}'.")
        if verbose:
            print("Connection status: OK")
            for table in TABLE_NAMES:
                columns = db_manager.get_table_info(table)
                count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
                print(f"\nTable '{table}' ({count} rows):")
                for column in columns:
                    flag = "  PRIMARY KEY" if column["pk"] else ""
                    print(f"   {column['name']:<14} {(column['type'] or ''):<12}{flag}")
        log_system_event("DB_INIT", "schema verified")
        return True
    except (DatabaseError, sqlite3.Error) as exc:
        if verbose:
            print("[ERROR] Database initialisation failed. See logs/system.log for details.")
        log_error("init_database", str(exc))
        return False


try:
    init_database(verbose=False)
except Exception as _exc:  # importing must never crash the program
    log_error("import_init", str(_exc))
