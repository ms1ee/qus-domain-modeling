"""SQLite database access: connection pool, transactions and schema setup.

The pool is bound to the current db_path and to the identity of the database file.
If db_path changes, or the file is deleted or replaced, pooled connections are discarded
so that every operation always reads and writes the database currently configured.

Foreign-key enforcement is disabled so that circulation records can be kept for
any student ID that borrows a book (no registration or authentication is required
to borrow). The REFERENCES clauses remain documented in the schema.
"""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,          -- Student ID
        Name VARCHAR(20) NOT NULL,                   -- Name
        Password VARCHAR(32) NOT NULL,               -- MD5 hash of password
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),                             -- Contact information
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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),  -- 1 borrowed, 0 returned/reserved
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),     -- reservation queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
)


def _file_identity(path):
    """(device, inode) of the database file, or None if it does not exist."""
    try:
        stat = os.stat(path)
        return (stat.st_dev, stat.st_ino)
    except OSError:
        return None


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support.

    Pool items are (connection, db_path) handles. Handles belonging to a previous
    database path or a replaced database file are closed instead of being reused."""

    def __init__(self, db_path=None, pool_size=5, timeout=10):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self.timeout = timeout
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_lock = threading.Lock()
        self._pool_path = None
        self._pool_identity = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError as exc:
            log_error("database_init", f"cannot create database directory: {exc}")

    def _create_connection(self, path):
        conn = sqlite3.connect(
            path,
            timeout=self.timeout,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN in transactions
        )
        conn.row_factory = sqlite3.Row
        return conn

    def _drain_locked(self):
        while True:
            try:
                conn, _path = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        """Return a (connection, path) handle for the current database."""
        path = self.db_path
        identity = _file_identity(path)
        with self._pool_lock:
            if self._pool_path != path or self._pool_identity != identity:
                self._drain_locked()
                self._pool_path = path
                self._pool_identity = identity
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection(path), path

    def _release(self, handle):
        if handle is None:
            return
        conn, path = handle
        if path != self.db_path or _file_identity(path) != self._pool_identity:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            return
        try:
            self._pool.put_nowait(handle)
        except queue.Full:
            conn.close()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        handle = None
        try:
            handle = self._acquire()
            rows = handle[0].execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(handle)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement; returns the affected row count (0 on error)."""
        handle = None
        try:
            handle = self._acquire()
            cursor = handle[0].execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            return 0
        finally:
            self._release(handle)

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside BEGIN IMMEDIATE ... COMMIT.
        Any exception rolls the transaction back and is re-raised."""
        handle = self._acquire()
        conn = handle[0]
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                self._safe_rollback(conn)
                raise
        finally:
            self._release(handle)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table_name):
        """Return the column metadata (PRAGMA table_info) of a known table."""
        if table_name not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def close_all(self):
        """Close all pooled connections."""
        with self._pool_lock:
            self._drain_locked()


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def query_in(conn, sql, params=()):
    """Run a SELECT on an existing (transactional) connection."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def update_in(conn, sql, params=()):
    """Run a write statement on an existing (transactional) connection."""
    return conn.execute(sql, tuple(params)).rowcount


def init_database():
    """Create the user, book and user_book tables if missing and ensure an administrator exists."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = query_in(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                print(f"Default administrator created: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD} "
                      "(please change this password).")
                log_system_event("init_database", "default administrator account created")
        log_system_event("init_database", "database schema verified")
        return True
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


def describe_schema():
    """Return {table name: list of column metadata dicts}."""
    return {name: db_manager.get_table_structure(name) for name in TABLE_NAMES}


init_database()
