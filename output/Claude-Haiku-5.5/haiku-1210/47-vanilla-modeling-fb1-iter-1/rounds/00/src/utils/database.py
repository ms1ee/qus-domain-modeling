"""SQLite database access: connection pool, parameterized queries, transactions."""
import contextlib
import os
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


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
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
       FOR EACH ROW BEGIN
           UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
       END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
       FOR EACH ROW BEGIN
           UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
       END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
       FOR EACH ROW BEGIN
           UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
           WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
       END""",
]


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._idle = []
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    def _connect(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_idle_locked(self):
        for conn in self._idle:
            _safe_close(conn)
        self._idle = []

    def _acquire(self):
        path = self.db_path
        with self._pool_lock:
            if self._pool_path != path:
                self._close_idle_locked()
                self._pool_path = path
            if self._idle:
                return self._idle.pop(), path
        try:
            return self._connect(path), path
        except (OSError, sqlite3.Error) as exc:
            log_error("connect", f"{exc} | path={path}")
            raise DatabaseError(
                "Cannot connect to the database. Check the database file and permissions."
            ) from exc

    def _release(self, conn, path):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            _safe_close(conn)
            return
        with self._pool_lock:
            if path == self.db_path and self._pool_path == path and len(self._idle) < DB_POOL_SIZE:
                self._idle.append(conn)
                return
        _safe_close(conn)

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of the block."""
        conn, path = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, path)

    def close_all(self):
        with self._pool_lock:
            self._close_idle_locked()

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run a write statement in its own committed transaction. Returns rowcount."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    conn.commit()
                    return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred while saving data.") from exc

    @contextlib.contextmanager
    def transaction(self):
        """Atomic block. Yields a connection; commits on success, rolls back on error.

        Statements inside the block must use the yielded connection only.
        """
        with self._write_lock:
            try:
                with self.connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        yield conn
                        conn.commit()
                    except BaseException:
                        conn.rollback()
                        raise
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError("The operation could not be completed and was rolled back.") from exc

    def test_connection(self) -> bool:
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("test_connection", f"{exc} | path={self.db_path}")
            return False
        finally:
            if conn is not None:
                _safe_close(conn)


db_manager = DatabaseManager(FILE_PATHS["database"])


def ensure_schema() -> bool:
    """Create the user, book and user_book tables if they are missing."""
    try:
        with db_manager.connection() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            conn.commit()
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("ensure_schema", str(exc))
        return False


def init_database() -> bool:
    """Report connection status, make sure the tables exist and print their structure."""
    print("Initializing database...")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the database path and permissions.")
        return False
    print("Database connection: OK")
    if not ensure_schema():
        print("Failed to create the database tables.")
        return False
    try:
        tables = db_manager.execute_query("SELECT name FROM sqlite_master WHERE type = 'table'")
        existing = {row["name"] for row in tables}
        missing = [name for name in REQUIRED_TABLES if name not in existing]
        if missing:
            print(f"Missing tables: {', '.join(missing)}")
            return False
        for table in REQUIRED_TABLES:
            print(f"\nTable: {table}")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                marker = "PRIMARY KEY" if column["pk"] else ""
                print(f"  {column['name']:<14} {column['type']:<14} {marker}")
    except DatabaseError as exc:
        print(f"Cannot read table structure: {exc}")
        return False
    log_system_event("DATABASE_INIT", f"Database ready at {db_manager.db_path}")
    print()
    return True


try:
    ensure_schema()
except Exception:
    pass
