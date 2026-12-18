"""SQLite access layer: connection pool, transactions, schema creation and status reporting.

Importing this module creates the PRD tables (user, book, user_book) if they are missing.
"""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.database_mode import db_mode_manager
from config.settings import DB_POOL_SIZE, ensure_directories
from utils.logger import log_error


class DatabaseOperationError(Exception):
    """A database failure whose message is safe to show to users."""


TABLE_SCHEMAS = {
    "user": """
        CREATE TABLE IF NOT EXISTS user (
            StudentId TEXT PRIMARY KEY,
            Name TEXT NOT NULL,
            Password TEXT NOT NULL,
            IsAdmin INTEGER DEFAULT 0,
            tel TEXT,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "book": """
        CREATE TABLE IF NOT EXISTS book (
            BookName TEXT NOT NULL,
            BookId TEXT PRIMARY KEY,
            Auth TEXT NOT NULL,
            Category TEXT,
            Publisher TEXT,
            PublishTime DATE,
            NumStorage INTEGER DEFAULT 0,
            NumCanBorrow INTEGER DEFAULT 0,
            NumBookinged INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "user_book": """
        CREATE TABLE IF NOT EXISTS user_book (
            Id INTEGER PRIMARY KEY AUTOINCREMENT,
            StudentId TEXT NOT NULL REFERENCES user(StudentId),
            BookId TEXT NOT NULL REFERENCES book(BookId),
            BorrowTime DATE NOT NULL,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
}

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool.

    `lock` is a re-entrant lock that serialises write operations and allows
    services to perform check-then-write sequences atomically.
    """

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self.lock = threading.RLock()
        self._pool = queue.LifoQueue(maxsize=self.pool_size)
        self._pool_path = db_path

    # ----- connection pool -------------------------------------------------
    def _new_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DATABASE_CONFIG.get("timeout", 10),
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        if self._pool_path != self.db_path:
            self.close_all()
            self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextmanager
    def connection(self):
        """Yield a pooled connection; roll back on error and always return it to the pool."""
        try:
            conn = self._acquire()
        except sqlite3.Error as exc:
            log_error("connection", str(exc))
            raise DatabaseOperationError(
                "Unable to connect to the database. Check the database file and its permissions."
            ) from exc
        try:
            yield conn
        except Exception:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(conn)

    def close_all(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- queries and updates ----------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | SQL: {sql}")
            raise DatabaseOperationError("A database error occurred while reading data.") from exc

    def scalar(self, sql, params=()):
        rows = self.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return value if value is not None else 0

    def execute_update(self, sql, params=()) -> int:
        with self.lock:
            try:
                with self.connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    conn.commit()
                    return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("update", f"{exc} | SQL: {sql}")
                raise DatabaseOperationError("A database error occurred while saving data.") from exc

    def execute_transaction(self, statements) -> bool:
        """Run (sql, params) pairs atomically. Rolls back everything on failure."""
        statements = list(statements)
        with self.lock:
            try:
                with self.connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    for sql, params in statements:
                        conn.execute(sql, tuple(params))
                    conn.commit()
                return True
            except sqlite3.Error as exc:
                log_error("transaction", f"{exc}")
                raise DatabaseOperationError(
                    "The operation could not be completed; all changes were rolled back."
                ) from exc

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False

    def table_columns(self, table) -> list:
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager(DATABASE_CONFIG["sqlite_path"])


def init_database(verbose=True) -> bool:
    """Create the PRD tables if they are missing. Optionally print the status."""
    ensure_directories()
    if not db_manager.test_connection():
        if verbose:
            print(f"Database connection: FAILED ({db_manager.db_path})")
        return False
    try:
        with db_manager.lock:
            with db_manager.connection() as conn:
                for ddl in TABLE_SCHEMAS.values():
                    conn.execute(ddl)
                for statement in INDEX_STATEMENTS:
                    conn.execute(statement)
                conn.commit()
    except (sqlite3.Error, DatabaseOperationError) as exc:
        log_error("database initialization", str(exc))
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False
    if verbose:
        show_database_status()
    return True


def show_database_status() -> bool:
    """Print the database mode, connection status and table structures."""
    print(f"Database mode : {db_mode_manager.mode}")
    print(f"Database file : {db_manager.db_path}")
    connected = db_manager.test_connection()
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    if not connected:
        return False
    try:
        for table in TABLE_SCHEMAS:
            columns = db_manager.table_columns(table)
            print(f"Table '{table}':")
            for col in columns:
                flags = " PRIMARY KEY" if col.get("pk") else ""
                flags += " NOT NULL" if col.get("notnull") else ""
                print(f"    - {col.get('name')} {col.get('type') or ''}{flags}")
    except DatabaseOperationError as exc:
        print(f"Could not read table structure: {exc}")
        return False
    return True


init_database(verbose=False)
