"""SQLite database access: connection pool, transactions and schema initialisation."""
import os
import queue
import sqlite3
import sys
import threading
from contextlib import contextmanager

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
    Name VARCHAR(20) NOT NULL,              -- Name
    Password VARCHAR(32) NOT NULL,          -- Password (MD5 encrypted)
    IsAdmin INT DEFAULT 0,                  -- 0: Regular User, 1: Administrator
    tel VARCHAR(30),                        -- Contact Information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,          -- Book Title
    BookId CHAR(30) PRIMARY KEY,            -- Book ID
    Auth VARCHAR(20) NOT NULL,              -- Author
    Category VARCHAR(10),                   -- Category
    Publisher VARCHAR(30),                  -- Publisher
    PublishTime DATE,                       -- Publication Time
    NumStorage INT DEFAULT 0,               -- Stock Quantity
    NumCanBorrow INT DEFAULT 0,             -- Available for Loan
    NumBookinged INT DEFAULT 0,             -- Number of Reservations
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

# Loans (BorrowState = 1), returned loans (BorrowState = 0, BookingState = 0)
# and reservations (BorrowState = 0, BookingState > 0 = queue position).
USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book (BookId),
    BorrowTime DATE NOT NULL,               -- Borrow Time
    ReturnTime DATE,                        -- Return Time
    BorrowState INT DEFAULT 0,              -- 0: Returned, 1: Borrowed (BIT(1) in MySQL)
    BookingState INT DEFAULT 0,             -- Reservation Queue (0: Not Reserved, >0: Queue Position)
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

INDEX_SQL = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
]


class DatabaseManager:
    """Pooled SQLite access. Writes are serialised with a lock; transactions use BEGIN IMMEDIATE."""

    TABLES = ("user", "book", "user_book")

    def __init__(self, db_path=None, pool_size=None):
        self._db_path = db_path or settings.DB_FILE
        self._pool_size = pool_size or settings.DB_POOL_SIZE
        self._pool = queue.Queue(maxsize=self._pool_size)
        self._write_lock = threading.RLock()

    @property
    def db_path(self) -> str:
        return self._db_path

    @db_path.setter
    def db_path(self, value: str):
        self.close_all()
        self._db_path = value

    def _open(self) -> sqlite3.Connection:
        try:
            directory = os.path.dirname(self._db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(
                self._db_path,
                timeout=settings.DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            raise DatabaseError(f"Cannot open database: {exc}") from exc

    def _acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open()

    def _release(self, conn: sqlite3.Connection):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it to the pool."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return rows as dictionaries keyed by column name."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("execute_query", str(exc))
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        try:
            with self._write_lock:
                with self.connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("execute_update", str(exc))
            raise DatabaseError(f"Database update failed: {exc}") from exc

    @contextmanager
    def transaction(self):
        """Atomic transaction. Yields a connection; commits on success, rolls back on any error."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    raise DatabaseError(f"Cannot start transaction: {exc}") from exc
                try:
                    yield conn
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("transaction", str(exc))
                    raise DatabaseError(f"Transaction failed: {exc}") from exc
                except BaseException:
                    self._rollback(conn)
                    raise

    @staticmethod
    def _rollback(conn: sqlite3.Connection):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def get_table_info(self) -> dict:
        """Return column metadata for each PRD table."""
        info = {}
        for table in self.TABLES:
            info[table] = self.execute_query(f"PRAGMA table_info({table})")
        return info

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database() -> bool:
    """Create the PRD tables if missing and ensure a default administrator exists."""
    try:
        settings.ensure_directories()
        with db_manager.transaction() as conn:
            conn.execute(USER_TABLE_SQL)
            conn.execute(BOOK_TABLE_SQL)
            conn.execute(USER_BOOK_TABLE_SQL)
            for statement in INDEX_SQL:
                conn.execute(statement)
            admin = conn.execute("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1").fetchone()
            if admin is None:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (
                        settings.DEFAULT_ADMIN_ID,
                        settings.DEFAULT_ADMIN_NAME,
                        encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD),
                    ),
                )
                log_system_event("DATABASE_INIT", "default administrator account created")
        log_system_event("DATABASE_INIT", f"schema ready at {db_manager.db_path}")
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        return False


if not init_database():
    print("Warning: database initialization failed. See logs/system.log for details.", file=sys.stderr)
