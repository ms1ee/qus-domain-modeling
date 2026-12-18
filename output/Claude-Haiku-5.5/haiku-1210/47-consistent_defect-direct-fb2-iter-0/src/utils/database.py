"""SQLite database access: connection pool, transactions, and schema setup."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DATABASE_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event

TABLES = ["user", "book", "user_book"]

USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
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
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
]


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class BusinessRuleError(Exception):
    """Raised when a business rule rejects an operation; the message is user-facing."""


DB_ERRORS = (DatabaseError, sqlite3.Error)


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers.

    If db_path is changed at runtime, the pool is rebuilt so that every
    subsequent operation uses the new database file.
    """

    def __init__(self, db_path: str = DATABASE_PATH, pool_size: int = DB_POOL_SIZE) -> None:
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._created = 0
        self._pool_path = db_path
        self._lock = threading.Lock()

    def _new_connection(self) -> sqlite3.Connection:
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self) -> None:
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def get_connection(self) -> sqlite3.Connection:
        """Take a connection from the pool, creating one if the pool is not full."""
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._created = 0
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.pool_size:
                conn = self._new_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a free database connection.") from exc

    def release_connection(self, conn) -> None:
        """Return a connection to the pool, rolling back any unfinished work."""
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            pass
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()
            with self._lock:
                self._created -= 1

    @contextlib.contextmanager
    def connection(self):
        """Context manager yielding a pooled connection that is always released."""
        conn = self.get_connection()
        try:
            yield conn
        finally:
            self.release_connection(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic write transaction. Uses BEGIN IMMEDIATE to lock the database for writing."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT statement and return rows as dictionaries."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("database_query", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def execute_update(self, sql: str, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement in its own transaction; returns affected rows."""
        try:
            with self.connection() as conn:
                try:
                    cursor = conn.execute(sql, tuple(params))
                    conn.commit()
                    return cursor.rowcount
                except sqlite3.Error:
                    conn.rollback()
                    raise
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("database_update", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError(f"Database update failed: {exc}") from exc

    def get_table_structure(self, table: str) -> list:
        """Return column information for a table (PRAGMA table_info)."""
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close_all(self) -> None:
        """Close every pooled connection."""
        self._drain_pool()
        with self._lock:
            self._created = 0


db_manager = DatabaseManager(DATABASE_PATH)


def init_database() -> bool:
    """Create the user, book, and user_book tables when they are missing."""
    try:
        with db_manager.transaction() as conn:
            conn.execute(USER_TABLE_SQL)
            conn.execute(BOOK_TABLE_SQL)
            conn.execute(USER_BOOK_TABLE_SQL)
            for statement in INDEX_SQL:
                conn.execute(statement)
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except (sqlite3.Error, DatabaseError, OSError) as exc:
        log_error("database_init", str(exc))
        return False


def report_database_status() -> bool:
    """Print the connection status and the structure of every PRD table."""
    print(f"Database mode: SQLite ({db_manager.db_path})")
    if not db_manager.test_connection():
        print("[ERROR] Cannot connect to the database. Check the file path and permissions.")
        return False
    print("[OK] Database connection established.")
    all_ok = True
    for table in TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
            print(f"[OK] Table '{table}' is accessible ({count} rows). Structure:")
            for column in db_manager.get_table_structure(table):
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"      - {column['name']:<14} {column['type']:<14}{pk}")
        except DB_ERRORS:
            print(f"[ERROR] Table '{table}' is not accessible.")
            all_ok = False
    return all_ok


init_database()
