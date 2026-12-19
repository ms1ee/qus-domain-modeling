"""SQLite database access: connection pool, transactions, schema creation.

Importing this module creates the PRD tables (user, book, user_book) when missing.
"""
import contextlib
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")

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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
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
)


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


def fetch_all(conn, sql: str, params=()) -> list:
    """Run a SELECT on an explicit connection and return rows as dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DatabaseManager:
    """Connection pool with parameterised queries and explicit transactions."""

    def __init__(self, db_path=None, pool_size: int = DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0
        self._state_lock = threading.Lock()
        self.write_lock = threading.RLock()

    def _open_connection(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        """Get a pooled connection, opening a new one if the pool is not full."""
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._state_lock:
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._open_connection()
            except sqlite3.Error:
                with self._state_lock:
                    self._created -= 1
                raise
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def release(self, conn) -> None:
        """Return a connection to the pool, rolling back any open transaction."""
        if conn is None:
            return
        healthy = True
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            healthy = False
        if healthy:
            try:
                self._pool.put_nowait(conn)
                return
            except queue.Full:
                pass
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._state_lock:
            self._created -= 1

    def execute_query(self, sql: str, params=()) -> list:
        """Run a read query and return a list of dictionaries (column name -> value)."""
        conn = None
        try:
            conn = self.acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc
        finally:
            self.release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run a single write statement (auto-committed). Returns the affected row count."""
        conn = None
        with self.write_lock:
            try:
                conn = self.acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred while writing data.") from exc
            finally:
                self.release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a group of statements atomically. Rolls back if the block raises."""
        conn = None
        with self.write_lock:
            try:
                conn = self.acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except Exception as exc:
                if conn is not None and conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError("A database error occurred. No changes were saved.") from exc
                raise
            finally:
                self.release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def get_table_structure(self, table: str) -> list:
        """Return PRAGMA table_info rows for one of the required tables."""
        if table not in REQUIRED_TABLES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def create_schema() -> None:
    """Create the PRD tables and indexes if they do not exist."""
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)


def init_database() -> bool:
    """Check the connection, ensure the schema exists and print the table structures."""
    print("Initializing database (SQLite)...")
    ensure_directories()
    if not db_manager.test_connection():
        print(f"[ERROR] Cannot connect to the database file: {db_manager.db_path}")
        return False
    print(f"[OK] Connected to database: {db_manager.db_path}")
    try:
        create_schema()
    except DatabaseError as exc:
        print(f"[ERROR] Could not create database schema: {exc}")
        return False

    all_ok = True
    for table in REQUIRED_TABLES:
        try:
            columns = db_manager.get_table_structure(table)
        except DatabaseError as exc:
            print(f"[ERROR] Cannot access table '{table}': {exc}")
            all_ok = False
            continue
        if not columns:
            print(f"[ERROR] Table '{table}' is missing.")
            all_ok = False
            continue
        print(f"[OK] Table '{table}' is accessible. Structure:")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            suffix = f" ({', '.join(flags)})" if flags else ""
            print(f"      {column['name']:<14} {column['type'] or 'UNKNOWN'}{suffix}")
    status = "Database is ready." if all_ok else "Database initialization finished with errors."
    print(status)
    log_system_event("database_init", status)
    return all_ok


# Create the PRD tables on import (silently).
ensure_directories()
try:
    create_schema()
except DatabaseError as _exc:
    log_error("schema_init", str(_exc))
