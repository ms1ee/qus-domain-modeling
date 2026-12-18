"""SQLite database access layer: connection pool, transactions and schema setup."""
import os
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure whose message is safe to show to end users."""


class TransactionAbort(Exception):
    """Raised inside a transaction block to roll back and report a user-facing message."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
        Name VARCHAR(20) NOT NULL,              -- Name
        Password VARCHAR(32) NOT NULL,          -- Password (MD5 encrypted)
        IsAdmin INT DEFAULT 0,                  -- 0: Regular User, 1: Administrator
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
        PublishTime DATE,                       -- Publication time
        NumStorage INT DEFAULT 0,               -- Stock quantity
        NumCanBorrow INT DEFAULT 0,             -- Available for loan
        NumBookinged INT DEFAULT 0,             -- Number of reservations
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,               -- Borrow time / reservation date
        ReturnTime DATE,                        -- Return time
        BorrowState INT DEFAULT 0,              -- 0: Returned, 1: Borrowed
        BookingState INT DEFAULT 0,             -- 0: not reserved, >0: queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
)

TABLE_NAMES = ("user", "book", "user_book")


def _friendly_message(exc):
    text = str(exc).lower()
    if "locked" in text or "busy" in text:
        return "The database is busy. Please try again shortly."
    if "unique" in text or "constraint" in text or "foreign key" in text:
        return "The operation conflicts with existing data (duplicate or linked record)."
    if "unable to open" in text:
        return "Cannot open the database file. Check the path and file permissions."
    return "A database error occurred. The operation was not completed."


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or FILE_PATHS["database_file"]
        self.pool_size = pool_size or DATABASE_CONFIG["pool_size"]
        self._pool = []  # list of (path, connection)
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DATABASE_CONFIG["timeout"], check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except Exception:
            pass

    def _acquire(self):
        path = self.db_path
        with self._pool_lock:
            stale = [conn for p, conn in self._pool if p != path]
            self._pool = [(p, conn) for p, conn in self._pool if p == path]
            reusable = self._pool.pop() if self._pool else None
        for conn in stale:
            self._close_quietly(conn)
        if reusable is not None:
            return path, reusable[1]
        return path, self._connect(path)

    def _release(self, path, conn, healthy=True):
        if healthy and path == self.db_path:
            with self._pool_lock:
                if len(self._pool) < self.pool_size:
                    self._pool.append((path, conn))
                    return
        self._close_quietly(conn)

    @staticmethod
    def _rollback(conn):
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass

    def close_all(self):
        """Close every pooled connection (used before restores and at shutdown)."""
        with self._pool_lock:
            pool, self._pool = self._pool, []
        for _, conn in pool:
            self._close_quietly(conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        path, conn, healthy = None, None, True
        try:
            path, conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            healthy = False
            log_error("DB_QUERY", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            if conn is not None:
                self._release(path, conn, healthy)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in its own committed transaction."""
        with self._write_lock:
            path, conn, healthy = None, None, True
            try:
                path, conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except (sqlite3.Error, OSError) as exc:
                healthy = False
                self._rollback(conn)
                log_error("DB_UPDATE", f"{exc} | sql={sql.strip()[:120]}")
                raise DatabaseError(_friendly_message(exc)) from exc
            finally:
                if conn is not None:
                    self._release(path, conn, healthy)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an atomic IMMEDIATE transaction.

        Raise TransactionAbort inside the block to roll back and return a message.
        Any other exception rolls back and propagates.
        """
        with self._write_lock:
            path, conn, healthy = None, None, True
            try:
                path, conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except TransactionAbort:
                self._rollback(conn)
                raise
            except (sqlite3.Error, OSError) as exc:
                healthy = False
                self._rollback(conn)
                log_error("DB_TRANSACTION", str(exc))
                raise DatabaseError(_friendly_message(exc)) from exc
            except Exception:
                self._rollback(conn)
                raise
            finally:
                if conn is not None:
                    self._release(path, conn, healthy)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def describe_tables(self):
        """Return human-readable lines describing the tables and their columns."""
        lines = []
        for table in TABLE_NAMES:
            columns = self.execute_query(f"PRAGMA table_info({table})")
            count = self.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            lines.append(f"Table '{table}' ({count} rows):")
            for column in columns:
                flags = []
                if column["pk"]:
                    flags.append("PRIMARY KEY")
                if column["notnull"]:
                    flags.append("NOT NULL")
                lines.append(f"    {column['name']:<14} {column['type'] or '':<14} {' '.join(flags)}".rstrip())
        return lines


def init_database(db_path=None):
    """Create the PRD tables and indexes if missing, and ensure a default administrator exists."""
    if db_path:
        db_manager.db_path = db_path
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
            row = conn.execute("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1").fetchone()
            if row["cnt"] == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", "Default administrator account created.")
        log_system_event("DB_INIT", f"Database schema verified at {db_manager.db_path}")
        return True
    except (DatabaseError, OSError) as exc:
        log_error("DB_INIT", str(exc))
        print(f"Database initialisation failed: {exc}")
        return False


db_manager = DatabaseManager()
init_database()
