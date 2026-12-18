"""SQLite database access layer: connection pooling, transactions and schema setup."""
import functools
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_CONNECTION_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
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
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class RuleViolation(Exception):
    """A business rule failed. Raised inside a transaction to roll it back."""


class DatabaseManager:
    def __init__(self, db_path=None, pool_size=DB_CONNECTION_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = self.db_path

    @staticmethod
    def _open(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def open_connection(self):
        """Open a new, unpooled connection to the current database file."""
        return self._open(self.db_path)

    def _drain_locked(self):
        while True:
            try:
                conn, _ = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        """Close all pooled connections (used on shutdown, restore and path changes)."""
        with self._lock:
            self._drain_locked()
            self._pool_path = self.db_path

    def _acquire(self):
        path = self.db_path
        conn = None
        with self._lock:
            if self._pool_path != path:
                self._drain_locked()
                self._pool_path = path
            try:
                conn, conn_path = self._pool.get_nowait()
                if conn_path != path:
                    conn.close()
                    conn = None
            except queue.Empty:
                conn = None
        if conn is not None:
            return conn, path
        try:
            return self._open(path), path
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", f"cannot open database: {exc}")
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc

    def _release(self, conn, path, healthy=True):
        with self._lock:
            if healthy and path == self.db_path and not self._pool.full():
                self._pool.put_nowait((conn, path))
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn, path = self._acquire()
        healthy = True
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            healthy = False
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred. Please try again.") from exc
        finally:
            self._release(conn, path, healthy)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE in autocommit mode. Returns the affected row count."""
        conn, path = self._acquire()
        healthy = True
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            healthy = False
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred. The change was not saved.") from exc
        finally:
            self._release(conn, path, healthy)

    @contextmanager
    def transaction(self):
        """Run a block atomically. Takes a write lock with BEGIN IMMEDIATE.

        Raising RuleViolation inside the block rolls back and re-raises it.
        """
        conn, path = self._acquire()
        healthy = True
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except RuleViolation:
            self._rollback(conn)
            raise
        except sqlite3.Error as exc:
            healthy = False
            self._rollback(conn)
            log_error("transaction", str(exc))
            raise DatabaseError("A database error occurred; the operation was rolled back.") from exc
        except BaseException:
            self._rollback(conn)
            raise
        finally:
            self._release(conn, path, healthy)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._open(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def get_table_info(self, table):
        """Return PRAGMA table_info rows for one of the required tables."""
        if table not in REQUIRED_TABLES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables if they are missing. Returns True on success."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("init_database", f"schema ready at {db_manager.db_path}")
        return True
    except Exception as exc:
        log_error("init_database", repr(exc))
        return False


def describe_database():
    """Return a human-readable description of the table structures."""
    lines = []
    for table in REQUIRED_TABLES:
        try:
            columns = db_manager.get_table_info(table)
        except DatabaseError:
            lines.append(f"  Table '{table}': unavailable")
            continue
        lines.append(f"  Table '{table}' ({len(columns)} columns)")
        for col in columns:
            pk = " PRIMARY KEY" if col["pk"] else ""
            nn = " NOT NULL" if col["notnull"] else ""
            lines.append(f"    - {col['name']}: {col['type'] or 'TEXT'}{nn}{pk}")
    return "\n".join(lines)


def _fallback(mode, message):
    if mode == "list":
        return []
    if mode == "none":
        return None
    return False, message


def safe_operation(mode="tuple"):
    """Decorator converting failures into safe return values.

    mode="tuple": returns (False, message); mode="list": returns []; mode="none": returns None.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except RuleViolation as exc:
                return _fallback(mode, str(exc))
            except DatabaseError as exc:
                return _fallback(mode, str(exc))
            except Exception as exc:
                log_error(func.__qualname__, repr(exc))
                return _fallback(mode, "An unexpected error occurred. Please try again.")
        return wrapper
    return decorator


try:
    init_database()
except Exception:
    pass
