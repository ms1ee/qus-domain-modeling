"""SQLite data access layer: connection pool, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.settings import DB_POOL_SIZE
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails. Messages are safe to display."""


def _safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.rollback()
    except sqlite3.Error:
        pass


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return the first row as a dict."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return all rows as dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool and transactions."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self._db_path = db_path or DATABASE_CONFIG["sqlite"]["path"]
        self._pool_size = pool_size
        self._pool = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        """Switch to another database file and make sure its schema exists."""
        self.close_all()
        self._db_path = value
        try:
            self.init_tables()
        except DatabaseError:
            # An unusable path is reported later by test_connection()/queries.
            pass

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        try:
            conn = sqlite3.connect(
                self._db_path,
                timeout=DATABASE_CONFIG["sqlite"]["timeout"],
                check_same_thread=False,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError("Could not connect to the database.") from exc

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None:
                self._pool = queue.Queue(maxsize=self._pool_size)
            return self._pool

    def _acquire(self):
        pool = self._get_pool()
        try:
            return pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        pool = self._get_pool()
        try:
            pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            pool, self._pool = self._pool, None
        if pool is None:
            return
        while True:
            try:
                pool.get_nowait().close()
            except queue.Empty:
                break
            except sqlite3.Error:
                pass

    @contextmanager
    def connection(self):
        """Borrow a pooled connection; it is returned (after rollback if needed)."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            _safe_rollback(conn)
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside an immediate transaction (commit or rollback)."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    if conn.in_transaction:
                        conn.commit()
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.commit()
                except sqlite3.Error as exc:
                    _safe_rollback(conn)
                    log_error("DB_TRANSACTION", str(exc))
                    raise DatabaseError(str(exc)) from exc
                except BaseException:
                    _safe_rollback(conn)
                    raise

    # ----- simple operations -----------------------------------------------
    def execute_query(self, sql, params=()):
        """Execute a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Execute a single write statement with auto-commit; return rowcount."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    conn.commit()
                    return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("DB_UPDATE", f"{exc} | sql={sql}")
                raise DatabaseError(str(exc)) from exc

    def test_connection(self):
        """Open a new connection to the current database file and run a probe.

        Directories are not created here: a missing or invalid location is
        reported as a failed connection.
        """
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def table_exists(self, table_name):
        rows = self.execute_query(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        )
        return bool(rows)

    def describe_table(self, table_name):
        """Return column metadata (PRAGMA table_info) for a known table."""
        if table_name not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table_name}")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def init_tables(self):
        """Create the PRD tables and indexes if they do not exist."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("DB_INIT", f"Schema verified for {self._db_path}")
        return True


def _ensure_default_directory():
    """Create the directory of the default database file (only the default path)."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(DATABASE_CONFIG["sqlite"]["path"])), exist_ok=True)
    except OSError as exc:
        log_error("DB_DIRECTORY", str(exc))


db_manager = DatabaseManager()


def init_database():
    """Create the library tables. Returns True on success."""
    try:
        return db_manager.init_tables()
    except DatabaseError:
        return False


_ensure_default_directory()
init_database()
