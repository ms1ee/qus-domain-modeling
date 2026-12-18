"""SQLite database access: connection pool, parameterized queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure carrying a user-friendly message."""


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
    # Note: an autoincrement LoanId is used instead of a composite (StudentId, BookId) key
    # because a user may hold up to two copies of the same book at once.
    """CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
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
]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self) -> None:
        self.db_path: str = FILE_PATHS["db_file"]
        self._pool: queue.Queue = queue.Queue()
        self._pool_lock = threading.RLock()
        self._pool_path: str | None = None

    # ----- connection handling -------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _reset_pool_if_needed(self) -> None:
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._close_pool()
                self._pool_path = self.db_path
                # Make sure the (possibly new) database file has the PRD tables.
                apply_schema(self)

    def _close_pool(self) -> None:
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self) -> sqlite3.Connection:
        self._reset_pool_if_needed()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn: sqlite3.Connection) -> None:
        if self._pool_path == self.db_path and self._pool.qsize() < DB_POOL_SIZE:
            self._pool.put(conn)
        else:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @staticmethod
    def _friendly(exc: Exception) -> str:
        if "locked" in str(exc).lower() or "busy" in str(exc).lower():
            return "The database is busy. Please try again in a moment."
        return "A database error occurred. Please try again later."

    @staticmethod
    def _rollback(conn: sqlite3.Connection | None) -> None:
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public API ------------------------------------------------------------
    def execute_query(self, sql: str, params=()) -> list[dict]:
        """Run a SELECT with '?' placeholders and return rows as dictionaries."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(self._friendly(exc)) from exc
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("database_update", f"{exc} | SQL: {sql}")
            raise DatabaseError(self._friendly(exc)) from exc
        finally:
            if conn is not None:
                self._release(conn)

    @staticmethod
    def fetch_all(conn: sqlite3.Connection, sql: str, params=()) -> list[dict]:
        """Run a query on an existing (transactional) connection."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @contextlib.contextmanager
    def transaction(self):
        """Atomic block using BEGIN IMMEDIATE (write lock). Commits on success, rolls back on error."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except DatabaseError:
            self._rollback(conn)
            raise
        except (sqlite3.Error, OSError) as exc:
            self._rollback(conn)
            log_error("database_transaction", str(exc))
            raise DatabaseError(self._friendly(exc)) from exc
        except Exception:
            self._rollback(conn)
            raise
        finally:
            if conn is not None:
                self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = self._connect()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table_name: str) -> list[dict]:
        """Return column information for one of the PRD tables."""
        if table_name not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def get_row_count(self, table_name: str) -> int:
        if table_name not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table_name}")
        rows = self.execute_query(f"SELECT COUNT(*) AS total FROM {table_name}")
        return int(rows[0]["total"]) if rows else 0


db_manager = DatabaseManager()


def apply_schema(manager: DatabaseManager) -> bool:
    """Create the PRD tables on the manager's database if they are missing."""
    try:
        with manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        return True
    except DatabaseError as exc:
        log_error("database_init", str(exc))
        return False


def init_database() -> bool:
    """Create the PRD tables (user, book, user_book) if they are missing."""
    ok = apply_schema(db_manager)
    if ok:
        log_system_event("database_init", f"Schema verified at {db_manager.db_path}")
    return ok


init_database()
