"""SQLite access layer: connection pool, parameterized queries and transactions."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (
    DB_FILE,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

GENERIC_DB_ERROR = "A database error occurred. Please try again later."


class BusinessRuleError(Exception):
    """Raised inside a transaction when a business rule rejects an operation."""


TABLE_NAMES = ("user", "book", "user_book")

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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
)


class DatabaseManager:
    """Manages a small pool of SQLite connections and provides helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)

    def _open(self):
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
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

    @contextlib.contextmanager
    def connection(self):
        """Yield a pooled connection; roll back on error and always return it to the pool."""
        conn = self._acquire()
        try:
            yield conn
        except BaseException:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside a write transaction (BEGIN IMMEDIATE with row locking)."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.commit()
            except BaseException:
                conn.rollback()
                raise

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns True on success."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
                conn.commit()
            return True
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            return False

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self):
        """Return {table_name: [(column, type, not_null, primary_key), ...]}."""
        structure = {}
        for table in TABLE_NAMES:
            rows = self.execute_query(f"PRAGMA table_info({table})")
            structure[table] = [
                (row["name"], row["type"], bool(row["notnull"]), bool(row["pk"])) for row in rows
            ]
        return structure


db_manager = DatabaseManager(DB_FILE)


def create_schema():
    """Create the PRD tables and indexes, and the default administrator if missing."""
    ok = True
    for statement in SCHEMA_STATEMENTS:
        ok = db_manager.execute_update(statement) and ok
    existing = db_manager.execute_query(
        "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
    )
    if not existing:
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        ) and ok
    return ok


def init_database(verbose=True):
    """Check the connection, create missing tables and optionally print the structure."""
    try:
        ensure_directories()
    except OSError as exc:
        log_error("DB_INIT", f"cannot create directories: {exc}")
        if verbose:
            print(f"[ERROR] Cannot create data/log directories: {exc}")
        return False

    connected = db_manager.test_connection()
    if verbose:
        status = "OK" if connected else "FAILED"
        print(f"Database connection: {status} ({db_manager.db_path})")
    if not connected:
        return False

    if not create_schema():
        if verbose:
            print("[ERROR] Could not create database tables. See logs/system.log.")
        return False

    log_system_event("DB_INIT", "schema verified")
    if verbose:
        for table, columns in db_manager.get_table_structure().items():
            print(f"Table '{table}':")
            for name, col_type, not_null, pk in columns:
                flags = []
                if pk:
                    flags.append("PK")
                if not_null:
                    flags.append("NOT NULL")
                print(f"    {name:<14} {col_type or '':<12} {' '.join(flags)}")
    return True


def _bootstrap():
    """Create the tables when this module is imported; never crash on import."""
    try:
        init_database(verbose=False)
    except Exception as exc:  # defensive: import must not crash the program
        log_error("DB_BOOTSTRAP", repr(exc))


_bootstrap()
