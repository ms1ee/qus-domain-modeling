"""SQLite data access layer: connection pool, transactions and schema setup."""

import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_DB_PATH,
    POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class BusinessRuleError(Exception):
    """Raised when a business rule prevents an operation (message is user-facing)."""


DB_ERRORS = (DatabaseError, sqlite3.Error, OSError)
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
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
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections and transactions."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._lock = threading.RLock()
        self._pool = []
        self._pool_path = None

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool_locked(self) -> None:
        for conn in self._pool:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._pool = []

    def _acquire(self) -> sqlite3.Connection:
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            if self._pool:
                return self._pool.pop()
        return self._create_connection()

    def _release(self, conn: sqlite3.Connection) -> None:
        with self._lock:
            if self._pool_path == self.db_path and len(self._pool) < POOL_SIZE:
                self._pool.append(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside a write transaction (BEGIN IMMEDIATE acquires the write lock).

        The transaction is committed when the block finishes and rolled back on any exception.
        """
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        finally:
            self._release(conn)

    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT and return rows as a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database_query", str(exc))
            raise DatabaseError("A database error occurred.") from exc

    def execute_update(self, sql: str, params=()) -> int:
        """Run a single INSERT/UPDATE/DELETE statement in autocommit mode. Returns the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("database_update", str(exc))
            raise DatabaseError("A database error occurred.") from exc

    def test_connection(self) -> bool:
        """Open a fresh connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(DEFAULT_DB_PATH)


def init_database() -> bool:
    """Create the user, book and user_book tables if missing and ensure a default administrator exists."""
    if not ensure_directories():
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1").fetchone()["total"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("default_admin", f"default administrator '{DEFAULT_ADMIN_ID}' ensured")
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except DB_ERRORS as exc:
        log_error("database_init", str(exc))
        print(f"[ERROR] Database initialisation failed: {exc}")
        return False


def describe_database() -> bool:
    """Report connection status and print the structure of each table."""
    connected = db_manager.test_connection()
    if not connected:
        print(f"[ERROR] Cannot connect to the database: {db_manager.db_path}")
        return False
    print(f"[OK] Database connection established: {db_manager.db_path}")
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DB_ERRORS as exc:
            print(f"[ERROR] Cannot read table '{table}': {exc}")
            return False
        if not columns:
            print(f"[WARNING] Table '{table}' is missing.")
            continue
        print(f"Table '{table}' ({len(columns)} columns):")
        for column in columns:
            key = "PK" if column["pk"] else ""
            print(f"    {column['name']:<14} {(column['type'] or ''):<16} {key}")
    return True


init_database()
