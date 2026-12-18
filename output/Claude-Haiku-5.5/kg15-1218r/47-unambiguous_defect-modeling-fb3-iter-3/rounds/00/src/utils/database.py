"""SQLite database access layer: connection pool, transactions and schema setup."""

import contextlib
import queue
import sqlite3

from config.settings import (
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book (StudentId, BorrowState)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def fetch_one(conn, sql, params=()):
    """Fetch a single row from an open connection as a dict, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path: str, pool_size: int = POOL_SIZE):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=pool_size)

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn: sqlite3.Connection) -> None:
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @staticmethod
    def _rollback(conn: sqlite3.Connection) -> None:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", str(exc))
            raise DatabaseError(DB_ERROR_MESSAGE) from exc
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode. Returns affected rows."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", str(exc))
            raise DatabaseError(DB_ERROR_MESSAGE) from exc
        finally:
            if conn is not None:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside a write transaction (commit on success, rollback on error)."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            if conn is not None:
                self._release(conn)
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError(DB_ERROR_MESSAGE) from exc

        try:
            yield conn
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            self._rollback(conn)
            self._release(conn)
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError(DB_ERROR_MESSAGE) from exc
        except BaseException:
            self._rollback(conn)
            self._release(conn)
            raise
        else:
            self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", str(exc))
            return False

    def close_all(self) -> None:
        """Close every pooled connection (used before restores and at shutdown)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def describe_tables(self) -> list:
        """Return human-readable structure and row counts of the core tables."""
        lines = []
        for table in TABLE_NAMES:
            columns = self.execute_query(f"PRAGMA table_info({table})")
            column_text = ", ".join(
                f"{col['name']} {col['type']}" + (" (PK)" if col["pk"] else "")
                for col in columns
            )
            count = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            lines.append(f"{table} [{count} rows]: {column_text}")
        return lines


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database() -> bool:
    """Create the PRD tables if missing and ensure a default administrator exists."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute(
                "SELECT COUNT(*) FROM user WHERE IsAdmin = 1"
            ).fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (
                        DEFAULT_ADMIN_ID,
                        DEFAULT_ADMIN_NAME,
                        encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD),
                    ),
                )
                log_system_event("INIT", "Default administrator account created")
        log_system_event("INIT", "Database schema verified")
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("INIT_DATABASE", str(exc))
        return False


# Create the PRD tables when this module is imported.
init_database()
