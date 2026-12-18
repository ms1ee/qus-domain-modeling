"""SQLite access layer: connection pool, parameterized queries, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure. The message is safe to show to users."""


class BusinessRuleError(Exception):
    """Raised inside a transaction when a business rule rejects the operation."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
        Name VARCHAR(20) NOT NULL,              -- Name
        Password VARCHAR(32) NOT NULL,          -- MD5 hash of the password
        IsAdmin INTEGER DEFAULT 0,              -- 0: regular user, 1: administrator
        tel VARCHAR(30),                        -- Contact information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,          -- Book title
        BookId CHAR(30) PRIMARY KEY,            -- Book ID
        Auth VARCHAR(20) NOT NULL,              -- Author
        Category VARCHAR(10),                   -- Category
        Publisher VARCHAR(30),                  -- Publisher
        PublishTime DATE,                       -- Publication date
        NumStorage INTEGER DEFAULT 0,           -- Stock quantity (total copies)
        NumCanBorrow INTEGER DEFAULT 0,         -- Copies available for loan
        NumBookinged INTEGER DEFAULT 0,         -- Number of active reservations
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,               -- Borrow (or reservation) date
        ReturnTime DATE,                        -- Return date
        BorrowState INTEGER DEFAULT 0,          -- 0: returned/none, 1: borrowed
        BookingState INTEGER DEFAULT 0,         -- 0: not reserved, >0: queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Connection pool plus helpers for queries, updates and transactions."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _create_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection (used on shutdown and before restores)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @staticmethod
    def _rollback(conn):
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    @staticmethod
    def _friendly_message(exc):
        text = str(exc).lower()
        if isinstance(exc, sqlite3.IntegrityError):
            return "The change conflicts with existing data (duplicate or invalid reference)."
        if "locked" in text or "busy" in text:
            return "The database is busy. Please try again shortly."
        return "A database error occurred. Please try again."

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError(self._friendly_message(exc)) from exc
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in its own committed transaction. Returns the affected row count."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                if conn is not None:
                    self._rollback(conn)
                log_error("DB_UPDATE", f"{exc} | sql={sql}")
                raise DatabaseError(self._friendly_message(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction with an exclusive write lock. Yields a connection.

        Commits on success, rolls back on any exception and re-raises it."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                if conn is not None:
                    self._rollback(conn)
                log_error("TRANSACTION", str(exc))
                raise DatabaseError(self._friendly_message(exc)) from exc
            except BaseException:
                if conn is not None:
                    self._rollback(conn)
                raise
            finally:
                if conn is not None:
                    self._release(conn)

    @staticmethod
    def tx_fetchall(conn, sql, params=()):
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def tx_fetchone(conn, sql, params=()):
        row = conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def tx_exec(conn, sql, params=()):
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database(verbose=False):
    """Create the user, book and user_book tables if missing and seed the default administrator."""
    for item in ensure_directories():
        print(f"[Warning] Could not create directory: {item}")
    if not db_manager.test_connection():
        print("[Database] Connection FAILED. Check the database path and permissions.")
        log_error("DB_INIT", "connection failed")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin = db_manager.tx_fetchone(conn, "SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
            if admin is None:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                print(f"[Database] Default administrator created: ID '{DEFAULT_ADMIN_ID}'. "
                      "The default password is set in config/settings.py; change it after first login.")
    except DatabaseError as exc:
        print(f"[Database] Initialization failed: {exc}")
        return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    if verbose:
        print("[Database] Connection OK; tables user, book and user_book are ready.")
    return True


init_database()
