"""SQLite database access: connection pool, transactions and schema initialisation.

Importing this module creates the PRD tables (user, book, user_book) when they
are missing and seeds a default administrator account.
"""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DATABASE,
    DB_FILE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

_DB_ERRORS = (sqlite3.Error, OSError)
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path, pool_size=5, timeout=10):
        self.db_path = db_path
        self.pool_size = pool_size
        self.timeout = timeout
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None
        self._local = threading.local()

    # ----- connection management -------------------------------------------------

    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.timeout,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN in transaction()
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._pool_path = None

    def _ensure_pool_locked(self):
        if self._pool_path != self.db_path:
            self.close_all()
            self._pool = queue.Queue(maxsize=self.pool_size)
            self._pool_path = self.db_path

    def _release(self, conn, healthy):
        with self._lock:
            if healthy and self._pool_path == self.db_path and not self._pool.full():
                self._pool.put_nowait(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def _connection(self):
        active = getattr(self._local, "conn", None)
        if active is not None:
            yield active
            return
        conn = None
        with self._lock:
            self._ensure_pool_locked()
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = None
        if conn is None:
            conn = self._open_connection()
        healthy = False
        try:
            yield conn
            healthy = True
        finally:
            self._release(conn, healthy)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside a single ACID transaction.

        Inside the block, execute_query/execute_update use the same connection.
        The transaction commits on success and rolls back on any exception.
        """
        if getattr(self._local, "conn", None) is not None:
            yield self._local.conn
            return
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self._local.conn = conn
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._local.conn = None

    # ----- query helpers ---------------------------------------------------------

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except _DB_ERRORS as exc:
            log_error("execute_query", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except _DB_ERRORS as exc:
            log_error("execute_update", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(str(exc)) from exc

    def get_table_info(self, table_name):
        """Return the column description of a table (PRAGMA table_info)."""
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except _DB_ERRORS as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(DB_FILE, pool_size=DATABASE["pool_size"], timeout=DATABASE["timeout"])


def init_database():
    """Create the PRD tables if missing and seed the default administrator.

    Returns True on success, False otherwise (the error is logged, never raised).
    """
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
            admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admins == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, 1, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("init_database", "Default administrator account created")
        log_system_event("init_database", "Database schema verified")
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        return False


def describe_database_status():
    """Return (connection_ok, lines) describing the connection and table structures."""
    lines = []
    ok = db_manager.test_connection()
    lines.append("Database mode : SQLite")
    lines.append(f"Database file : {db_manager.db_path}")
    lines.append(f"Connection    : {'OK' if ok else 'FAILED'}")
    if ok:
        for table in TABLE_NAMES:
            try:
                columns = db_manager.get_table_info(table)
            except DatabaseError:
                lines.append(f"  table {table}: unavailable")
                continue
            description = ", ".join(f"{c['name']} {c['type']}" for c in columns)
            lines.append(f"  table {table}: {description}")
    return ok, lines


_SCHEMA_READY = init_database()
