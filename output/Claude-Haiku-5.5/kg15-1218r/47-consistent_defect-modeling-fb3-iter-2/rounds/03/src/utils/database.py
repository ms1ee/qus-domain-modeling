"""SQLite access layer: connection pooling, transactions and schema management."""

import os
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event

TABLE_ORDER = ["user", "book", "user_book"]

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseError(Exception):
    """Friendly database error; the original exception is kept in `original`."""

    def __init__(self, message: str, original: Exception | None = None) -> None:
        super().__init__(message)
        self.original = original


def _safe_close(conn: sqlite3.Connection) -> None:
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _rollback(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Manages a small pool of SQLite connections and serialises write access."""

    def __init__(self, db_path: str, pool_size: int = DB_POOL_SIZE) -> None:
        self.db_path = db_path
        self.pool_size = max(1, pool_size)
        self._write_lock = threading.RLock()
        self._pool_lock = threading.Lock()
        self._idle: list[tuple[str, sqlite3.Connection]] = []

    @property
    def lock(self) -> threading.RLock:
        """Lock that serialises writes; also used by backup/restore."""
        return self._write_lock

    def set_db_path(self, path: str) -> None:
        with self._pool_lock:
            self.db_path = path
        self.close_all()

    def close_all(self) -> None:
        with self._pool_lock:
            idle, self._idle = self._idle, []
        for _, conn in idle:
            _safe_close(conn)

    def _connect(self, path: str) -> sqlite3.Connection:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self) -> tuple[str, sqlite3.Connection]:
        with self._pool_lock:
            path = self.db_path
            while self._idle:
                idle_path, conn = self._idle.pop()
                if idle_path == path:
                    return path, conn
                _safe_close(conn)
        return path, self._connect(path)

    def _release(self, path: str, conn: sqlite3.Connection) -> None:
        with self._pool_lock:
            if path == self.db_path and len(self._idle) < self.pool_size:
                self._idle.append((path, conn))
                return
        _safe_close(conn)

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it."""
        try:
            path, conn = self._acquire()
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECT", str(exc))
            raise DatabaseError(
                "Cannot connect to the database. Please check the database file and permissions.", exc
            ) from exc
        try:
            yield conn
        finally:
            self._release(path, conn)

    def execute_query(self, sql: str, params=()) -> list[dict]:
        """Run a SELECT statement and return rows as dictionaries."""
        with self.connection() as conn:
            try:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
            except sqlite3.Error as exc:
                log_error("QUERY", f"{exc} | sql={sql.strip()[:200]}")
                raise DatabaseError("A database error occurred while reading data.", exc) from exc

    def execute_update(self, sql: str, params=()) -> int:
        """Run a single write statement (auto-committed). Returns the affected row count."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
                except sqlite3.Error as exc:
                    log_error("UPDATE", f"{exc} | sql={sql.strip()[:200]}")
                    raise DatabaseError("A database error occurred while saving data.", exc) from exc

    @contextmanager
    def transaction(self):
        """Atomic unit of work. Commits on success, rolls back on any exception."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    raise DatabaseError("Could not start a database transaction.", exc) from exc
                try:
                    yield conn
                except sqlite3.Error as exc:
                    _rollback(conn)
                    log_error("TRANSACTION", str(exc))
                    raise DatabaseError("The database operation failed and was rolled back.", exc) from exc
                except BaseException:
                    _rollback(conn)
                    raise
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    _rollback(conn)
                    raise DatabaseError("Could not commit the database transaction.", exc) from exc

    def test_connection(self) -> bool:
        """Open a fresh connection to the current database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECTION_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                _safe_close(conn)

    def describe_tables(self) -> dict:
        """Return the column metadata of the PRD tables."""
        structure = {}
        for table in TABLE_ORDER:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure


db_manager = DatabaseManager(FILE_PATHS["db_path"])


def init_database(verbose: bool = False) -> bool:
    """Create the user, book and user_book tables if they are missing."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
    except DatabaseError as exc:
        log_error("INIT_DATABASE", str(exc))
        if verbose:
            print(f"  [ERROR] {exc}")
        return False
    log_system_event("DATABASE_INIT", f"Schema verified at {db_manager.db_path}")
    return True


def report_database_status() -> bool:
    """Print connection status and table structure. Returns True when the database is usable."""
    print(f"  Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  [ERROR] Cannot connect to the database. Check the file path and permissions.")
        return False
    print("  [OK] Database connection established.")
    if not init_database(verbose=True):
        print("  [ERROR] Could not initialise the database tables.")
        return False
    print("  [OK] Tables verified: user, book, user_book")
    try:
        structure = db_manager.describe_tables()
    except DatabaseError:
        print("  [WARNING] Could not read table structure information.")
        return True
    for table, columns in structure.items():
        print(f"    Table '{table}':")
        for column in columns:
            pk_flag = " PRIMARY KEY" if column.get("pk") else ""
            print(f"      - {column['name']} ({column['type'] or 'TEXT'}){pk_flag}")
    return True


try:
    init_database()
except Exception as _exc:  # Import-time setup must never crash the program.
    log_error("IMPORT_INIT", str(_exc))
