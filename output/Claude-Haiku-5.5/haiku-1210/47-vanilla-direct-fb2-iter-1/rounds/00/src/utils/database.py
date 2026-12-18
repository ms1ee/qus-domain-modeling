"""SQLite access layer: connection pool, parameterized queries, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INT DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INT DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseError(Exception):
    """Database failure. The message is safe to display to end users."""


def _friendly_message(exc):
    text = str(exc).lower()
    if "locked" in text or "busy" in text:
        return "The database is busy. Please try again in a moment."
    if "unique" in text or "constraint" in text:
        return "The data conflicts with existing records."
    return "A database error occurred. Please try again later."


class DatabaseManager:
    """Pooled SQLite connections with parameterized queries and BEGIN IMMEDIATE transactions."""

    POOL_SIZE = 5

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=self.POOL_SIZE)
        self._tx_lock = threading.RLock()

    def _open(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        try:
            conn = self._acquire()
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the data directory permissions.") from exc
        try:
            yield conn
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically. Commits on success, rolls back on any exception."""
        with self._tx_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except BaseException as exc:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    if isinstance(exc, sqlite3.Error):
                        log_error("DB_TRANSACTION", str(exc))
                        raise DatabaseError(_friendly_message(exc)) from exc
                    raise

    @staticmethod
    def fetch_with(conn, sql, params=()):
        """Run a SELECT on an existing connection (used inside transactions)."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def execute_with(conn, sql, params=()):
        """Run a write statement on an existing connection and return the row count."""
        return conn.execute(sql, tuple(params)).rowcount

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError(_friendly_message(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode. Returns affected row count."""
        try:
            with self.connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError(_friendly_message(exc)) from exc

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        try:
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False

    def reset_pool(self):
        """Close all pooled connections (used when the database file changes)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        self.reset_pool()


db_manager = DatabaseManager(FILE_PATHS["database"])


def _print_structure():
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"[DB] Table '{table}':")
        for col in columns:
            flag = "PRIMARY KEY" if col["pk"] else ""
            print(f"       - {col['name']:<14} {str(col['type'] or ''):<14} {flag}".rstrip())


def init_database(verbose=True):
    """Create the PRD tables if missing and ensure a default administrator exists.

    Returns True on success, False on failure. Prints status when verbose is True.
    """
    created_admin = False
    try:
        ensure_directories()
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            rows = db_manager.fetch_with(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if rows[0]["c"] == 0:
                cursor = conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                created_admin = cursor.rowcount > 0
    except (DatabaseError, OSError) as exc:
        log_error("DB_INIT", str(exc))
        if verbose:
            print(f"[DB] Initialization failed: {exc}. Check that the data directory is writable.")
        return False

    if verbose:
        print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
        print("[DB] Required tables verified: " + ", ".join(TABLE_NAMES))
        if created_admin:
            print(f"[DB] Default administrator created (ID: {DEFAULT_ADMIN_ID}, "
                  f"password: {DEFAULT_ADMIN_PASSWORD}). Change it after the first login.")
        try:
            _print_structure()
        except DatabaseError as exc:
            print(f"[DB] Could not read table structure: {exc}")
    return True


init_database(verbose=False)
