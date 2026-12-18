"""SQLite database access: connection pool, query helpers, transactions and schema setup."""
import os
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_PATH,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER NOT NULL DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER NOT NULL DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER NOT NULL DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER NOT NULL DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class TransactionAbort(Exception):
    """Raised inside a transaction to roll it back and report a business rule violation."""


class DatabaseManager:
    """Manages a small pool of SQLite connections and provides query helpers.

    Connections run in autocommit mode; explicit transactions use BEGIN IMMEDIATE.
    Writes are serialised by a process-wide lock to avoid concurrency conflicts.
    """

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._idle = []
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self, path):
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        path = self.db_path
        conn = None
        with self._pool_lock:
            while self._idle:
                idle_path, idle_conn = self._idle.pop()
                if idle_path == path:
                    conn = idle_conn
                    break
                self._close_quietly(idle_conn)
        if conn is None:
            conn = self._open_connection(path)
        return path, conn

    def _release(self, path, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        with self._pool_lock:
            if path == self.db_path and len(self._idle) < self.pool_size:
                self._idle.append((path, conn))
                return
        self._close_quietly(conn)

    def close_idle_connections(self):
        """Close all pooled connections (used on shutdown and before restore)."""
        with self._pool_lock:
            idle, self._idle = self._idle, []
        for _, conn in idle:
            self._close_quietly(conn)

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts (empty on error)."""
        path = conn = None
        try:
            path, conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | sql={sql}")
            return []
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE statement. Returns True on success."""
        with self._write_lock:
            path = conn = None
            try:
                path, conn = self._acquire()
                conn.execute(sql, tuple(params))
                return True
            except sqlite3.Error as exc:
                log_error("database update", f"{exc} | sql={sql}")
                return False
            finally:
                if conn is not None:
                    self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside BEGIN IMMEDIATE ... COMMIT.

        Any exception rolls the transaction back and is re-raised.
        """
        with self._write_lock:
            path, conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                if conn.in_transaction:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                raise
            finally:
                self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection test", f"{self.db_path}: {exc}")
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)


db_manager = DatabaseManager()


def print_table_structure(tables=TABLE_NAMES):
    """Print the column definitions of the PRD tables."""
    for table in tables:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"  Table '{table}' ({len(columns)} columns)")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PK")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {str(col['type'] or ''):<16} {' '.join(flags)}")


def init_database(verbose=True):
    """Create the PRD tables if missing and ensure a default administrator exists.

    Returns True when the database is ready, False otherwise.
    """
    try:
        os.makedirs(os.path.dirname(db_manager.db_path), exist_ok=True)
    except OSError as exc:
        log_error("database init", str(exc))
        if verbose:
            print(f"[ERROR] Cannot create database directory: {exc}")
        return False

    if not db_manager.test_connection():
        if verbose:
            print(f"[ERROR] Cannot connect to the database: {db_manager.db_path}")
        return False

    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("default administrator", f"created account '{DEFAULT_ADMIN_ID}'")
    except sqlite3.Error as exc:
        log_error("database init", str(exc))
        if verbose:
            print(f"[ERROR] Database initialisation failed: {exc}")
        return False

    if verbose:
        print(f"[INFO] Database connection OK: {db_manager.db_path}")
        print("[INFO] Table structure:")
        print_table_structure()
    log_system_event("database initialised", db_manager.db_path)
    return True


# Create the schema when this module is imported.
init_database(verbose=False)
