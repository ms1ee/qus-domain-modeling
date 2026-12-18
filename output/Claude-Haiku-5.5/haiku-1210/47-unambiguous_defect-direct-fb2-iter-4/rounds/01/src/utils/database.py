"""SQLite access layer with a connection pool, transactions and schema setup."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import DB_TIMEOUT_SECONDS, FILE_PATHS, POOL_SIZE, ensure_directories
from utils.logger import log_error, log_system_event

CONNECTION_ERROR = "Unable to connect to the database. Check the database file and permissions."
GENERIC_DB_ERROR = "A database error occurred. Please try again."
ALLOWED_TABLES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is user-friendly."""


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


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
        BookId VARCHAR(30) PRIMARY KEY,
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
        StudentId VARCHAR(20) NOT NULL,
        BookId VARCHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
)


class Transaction:
    """Thin wrapper around a connection that is used inside a transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, tuple(params)).fetchall()]

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Manages a pool of SQLite connections and executes parameterized SQL."""

    def __init__(self, db_path=None):
        self._lock = threading.RLock()
        self._db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=POOL_SIZE)
        self._generation = 0

    @property
    def db_path(self) -> str:
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._lock:
            if value != self._db_path:
                self._db_path = value
                self.close_all()

    def close_all(self):
        """Close every pooled connection (used on shutdown and restore)."""
        with self._lock:
            self._generation += 1
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def _new_connection(self, path):
        ensure_directories()
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextlib.contextmanager
    def _connection(self):
        with self._lock:
            path = self._db_path
            generation = self._generation
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = None
        if conn is None:
            try:
                conn = self._new_connection(path)
            except sqlite3.Error as exc:
                log_error("DB_CONNECT", str(exc))
                raise DatabaseError(CONNECTION_ERROR) from exc
        try:
            yield conn
        finally:
            try:
                if conn.in_transaction:
                    conn.rollback()
            except sqlite3.Error:
                pass
            with self._lock:
                reusable = generation == self._generation and not self._pool.full()
                if reusable:
                    self._pool.put_nowait(conn)
            if not reusable:
                conn.close()

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return rows as dictionaries keyed by column name."""
        with self._connection() as conn:
            try:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
            except sqlite3.Error as exc:
                log_error("QUERY", f"{exc} | SQL: {sql}")
                raise DatabaseError(GENERIC_DB_ERROR) from exc

    def execute_update(self, sql, params=()) -> int:
        """Run a single INSERT/UPDATE/DELETE/DDL statement and commit it."""
        with self._connection() as conn:
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("UPDATE", f"{exc} | SQL: {sql}")
                raise DatabaseError(GENERIC_DB_ERROR) from exc

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically. Raise BusinessError to roll back."""
        with self._connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield Transaction(conn)
                conn.commit()
            except BusinessError:
                conn.rollback()
                raise
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("TRANSACTION", str(exc))
                raise DatabaseError(GENERIC_DB_ERROR) from exc
            except Exception:
                conn.rollback()
                raise

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            ensure_directories()
            conn = sqlite3.connect(self._db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("DB_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table_name) -> list:
        """Return PRAGMA table_info rows for one of the PRD tables."""
        if table_name not in ALLOWED_TABLES:
            return []
        try:
            return self.execute_query(f"PRAGMA table_info({table_name})")
        except DatabaseError:
            return []


def init_database() -> bool:
    """Create the user, book and user_book tables if they are missing."""
    try:
        for statement in SCHEMA_STATEMENTS:
            db_manager.execute_update(statement)
        log_system_event("DB_INIT", "Schema verified (user, book, user_book)")
        return True
    except DatabaseError:
        return False


db_manager = DatabaseManager()
_SCHEMA_READY = init_database()
