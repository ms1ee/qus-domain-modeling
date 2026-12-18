"""SQLite connection pool, transaction helper, and schema creation."""
import contextlib
import os
import queue
import sqlite3

from config import settings
from utils.logger import log_error, log_system_event

DB_ERRORS = (sqlite3.Error, OSError)
DB_ERROR_MESSAGE = "A database error occurred. Please try again."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName TEXT NOT NULL,
        BookId TEXT PRIMARY KEY,
        Auth TEXT NOT NULL,
        Category TEXT,
        Publisher TEXT,
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL REFERENCES user(StudentId) ON DELETE RESTRICT ON UPDATE CASCADE,
        BookId TEXT NOT NULL REFERENCES book(BookId) ON DELETE RESTRICT ON UPDATE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_updated AFTER UPDATE ON user
    FOR EACH ROW BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_book_updated AFTER UPDATE ON book
    FOR EACH ROW BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_book_updated AFTER UPDATE ON user_book
    FOR EACH ROW BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
        WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
    END
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool and transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or settings.DB_FILE
        self._pool = queue.Queue(maxsize=settings.POOL_SIZE)

    @staticmethod
    def _open(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=settings.DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        path = self.db_path
        while True:
            try:
                pooled_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if pooled_path == path:
                return path, conn
            _safe_close(conn)
        return path, self._open(path)

    def _release(self, path, conn):
        try:
            self._pool.put_nowait((path, conn))
        except queue.Full:
            _safe_close(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows. Returns [] on failure."""
        try:
            path, conn = self._acquire()
        except DB_ERRORS as exc:
            log_error("database connection", str(exc))
            return []
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("database query", str(exc))
            return []
        finally:
            self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
        path, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in its own transaction. Returns affected row count.
        Raises sqlite3.Error on failure (after rollback)."""
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        try:
            conn = self._open(self.db_path)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                _safe_close(conn)
            return True
        except DB_ERRORS as exc:
            log_error("connection test", str(exc))
            return False

    def close_all(self):
        """Close all pooled connections (used before restoring a backup)."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            _safe_close(conn)


db_manager = DatabaseManager()


def create_tables():
    """Create the user, book and user_book tables (and triggers/indexes) if missing."""
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)


def init_database():
    """Check the connection, ensure the schema exists, and print the table structure.
    Returns True when all tables are accessible."""
    print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"ERROR: could not connect to the database at {db_manager.db_path}")
        return False
    try:
        create_tables()
    except DB_ERRORS as exc:
        print(f"ERROR: could not create database tables: {exc}")
        log_error("database initialization", str(exc))
        return False
    print(f"Database connected: SQLite ({db_manager.db_path})")
    all_ok = True
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        if not columns:
            print(f"  Table '{table}': NOT ACCESSIBLE")
            all_ok = False
            continue
        count_rows = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")
        total = count_rows[0]["total"] if count_rows else 0
        print(f"  Table '{table}' ({len(columns)} columns, {total} records):")
        for column in columns:
            pk_flag = " PRIMARY KEY" if column["pk"] else ""
            print(f"      - {column['name']} {column['type']}{pk_flag}")
    log_system_event("database initialization", "tables checked" if all_ok else "table check failed")
    return all_ok


try:
    create_tables()
except DB_ERRORS as _exc:
    log_error("schema creation on import", str(_exc))
