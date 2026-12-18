"""SQLite database access layer: connection pool, transactions and schema setup.

Importing this module creates the PRD tables (user, book, user_book) when they
are missing, and ensures the default administrator account exists. Every new
pooled connection also ensures the schema exists, so switching ``db_path`` to a
new database file works without extra setup.
"""

import contextlib
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import DB_SETTINGS, FILE_PATHS, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """A database operation failed. Details are written to the system log."""


class BusinessRuleError(Exception):
    """A business rule was violated. The message is safe to show to users."""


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
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    """CREATE TRIGGER IF NOT EXISTS trg_user_updated AFTER UPDATE ON user
    BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_updated AFTER UPDATE ON book
    BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_updated AFTER UPDATE ON user_book
    BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
        WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
    END""",
)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dict rows."""
    cursor = conn.execute(sql, tuple(params))
    return [dict(row) for row in cursor.fetchall()]


def ensure_schema(conn):
    """Create the PRD tables and triggers on ``conn`` and ensure an administrator exists."""
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    admins = fetch_all(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
    if admins == 0:
        existing = fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if existing:
            conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        else:
            conn.execute(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
        log_system_event("init", "Default administrator account ensured (student ID: admin).")
    conn.commit()


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size or DB_SETTINGS["pool_size"]
        self.timeout = DB_SETTINGS["timeout_seconds"]
        self._idle = queue.Queue()
        self._pool_lock = threading.Lock()
        self._pool_path = self.db_path
        self._open_count = 0
        self.write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        """Open a connection, enable foreign keys and ensure the schema exists."""
        ensure_directories()
        conn = sqlite3.connect(path, timeout=self.timeout, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            ensure_schema(conn)
        except sqlite3.Error:
            self._close_quietly(conn)
            raise
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _drain_locked(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)
        self._open_count = 0

    def _acquire(self):
        """Return ``(path, connection)`` from the pool, opening one if needed."""
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_locked()
                self._pool_path = self.db_path
            path = self._pool_path
            if not self._idle.empty():
                return path, self._idle.get_nowait()
            if self._open_count < self.pool_size:
                try:
                    conn = self._connect(path)
                except sqlite3.Error as exc:
                    log_error("connect", str(exc))
                    raise DatabaseError("Cannot connect to the database.") from exc
                self._open_count += 1
                return path, conn
        try:
            return path, self._idle.get(timeout=self.timeout)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _release(self, path, conn, broken=False):
        with self._pool_lock:
            if broken or path != self._pool_path:
                self._close_quietly(conn)
                self._open_count = max(0, self._open_count - 1)
            else:
                if conn.in_transaction:
                    self._safe_rollback(conn)
                self._idle.put(conn)

    @staticmethod
    def _safe_rollback(conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection (used before shutdown)."""
        with self._pool_lock:
            self._drain_locked()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT with ``?`` placeholders and return dict rows."""
        path, conn = self._acquire()
        try:
            return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError("Database query failed.") from exc
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()) -> int:
        """Run a single write statement in its own transaction; return rowcount."""
        with self.write_lock:
            path, conn = self._acquire()
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                self._safe_rollback(conn)
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError("Database update failed.") from exc
            finally:
                self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an IMMEDIATE transaction.

        The transaction commits when the block finishes normally and rolls back
        on any exception (ACID atomicity). Write access is serialised by a lock.
        """
        with self.write_lock:
            path, conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                self._safe_rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError("Transaction failed and was rolled back.") from exc
            except BaseException:
                self._safe_rollback(conn)
                raise
            finally:
                self._release(path, conn)

    def test_connection(self) -> bool:
        """Open a fresh connection to ``db_path`` and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def get_table_info(self, table_name) -> list:
        """Return column metadata rows for ``table_name`` (PRAGMA table_info)."""
        if table_name not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def create_tables(self) -> bool:
        """Create the PRD tables if missing and ensure an administrator exists."""
        with self.transaction() as conn:
            ensure_schema_statements_only(conn)
        return True


def ensure_schema_statements_only(conn):
    """Run schema statements and admin check inside an existing transaction."""
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    admins = fetch_all(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")[0]["total"]
    if admins == 0:
        existing = fetch_all(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if existing:
            conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        else:
            conn.execute(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
        log_system_event("init", "Default administrator account ensured (student ID: admin).")


db_manager = DatabaseManager()


def init_database(verbose=True) -> bool:
    """Check the connection, create tables and report the structure to the console."""
    ensure_directories()
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if verbose:
        print(f"[DB] Mode: {mode.upper()} | File: {db_manager.db_path}")
        if db_mode_manager.last_message and mode != "sqlite":
            print(f"[DB] {db_mode_manager.last_message}")
    if not db_manager.test_connection():
        print("[DB] ERROR: cannot connect to the database. Check the data directory permissions.")
        return False
    try:
        db_manager.create_tables()
    except DatabaseError:
        print("[DB] ERROR: failed to create the tables. See logs/system.log for details.")
        return False
    if verbose:
        print("[DB] Connection OK. Tables verified: user, book, user_book")
        for table in TABLE_NAMES:
            print(f"[DB] Table '{table}':")
            try:
                for column in db_manager.get_table_info(table):
                    pk_mark = " PRIMARY KEY" if column.get("pk") else ""
                    print(f"       - {column['name']} {column['type']}{pk_mark}")
            except DatabaseError:
                print("       (structure unavailable)")
    return True


def _bootstrap_schema():
    ensure_directories()
    try:
        db_manager.create_tables()
    except (DatabaseError, OSError) as exc:
        log_error("startup", str(exc))


_bootstrap_schema()
