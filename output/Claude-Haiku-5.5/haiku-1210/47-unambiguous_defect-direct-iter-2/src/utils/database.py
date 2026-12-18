"""SQLite database access layer with connection pooling, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_FILE, DB_POOL_SIZE
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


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
        StudentId VARCHAR(20) NOT NULL,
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
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class ConnectionPool:
    """A simple bounded pool of SQLite connections."""

    def __init__(self, path, size):
        self.path = path
        self._queue = queue.Queue(maxsize=size)

    def _new_connection(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            conn = sqlite3.connect(self.path, timeout=10, check_same_thread=False, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            return conn
        except (OSError, sqlite3.Error) as exc:
            log_error("connection", str(exc))
            raise DatabaseError("Cannot open the database. Check the data directory and file permissions.") from exc

    def acquire(self):
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def release(self, conn):
        try:
            self._queue.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        while True:
            try:
                conn = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


class DatabaseManager:
    """Central access point for all database operations."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.write_lock = threading.RLock()
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                self._pool = ConnectionPool(self.db_path, DB_POOL_SIZE)
                self._pool_path = self.db_path
            return self._pool

    def reset_pool(self):
        """Close all pooled connections (used after restoring a backup)."""
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
            self._pool = None

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        pool = self._get_pool()
        conn = pool.acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError("Database query failed.") from exc
        finally:
            pool.release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a cursor inside an atomic write transaction.

        The transaction is committed when the block finishes normally and rolled
        back if anything raises. A process-wide lock serialises writers.
        """
        with self.write_lock:
            pool = self._get_pool()
            conn = pool.acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.cursor()
                yield cursor
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError("A database error occurred. The operation was cancelled.") from exc
            except BaseException:
                self._rollback(conn)
                raise
            finally:
                pool.release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE in its own transaction. Returns the affected row count."""
        with self.transaction() as cursor:
            cursor.execute(sql, tuple(params))
            return cursor.rowcount

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("connection test", str(exc))
            return False


db_manager = DatabaseManager(DB_FILE)


def init_database(verbose=False):
    """Create the user, book and user_book tables if they are missing. Returns True on success."""
    try:
        with db_manager.transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)
    except DatabaseError as exc:
        print(f"Database initialisation failed: {exc}")
        return False
    log_system_event("database initialised", db_manager.db_path)
    if verbose:
        print(f"Database initialised at {db_manager.db_path}")
    return True


def describe_tables():
    """Return {table_name: [column info rows]} for the PRD tables."""
    result = {}
    for table in ("user", "book", "user_book"):
        try:
            result[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError:
            result[table] = []
    return result


init_database()
