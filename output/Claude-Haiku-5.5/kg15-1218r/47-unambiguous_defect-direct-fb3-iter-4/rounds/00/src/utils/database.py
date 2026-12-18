"""SQLite database access layer: connection pool, transactions and schema setup."""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. No changes were saved. Please try again."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseError(Exception):
    """Raised when a transactional database operation fails."""


class DatabaseManager:
    """Manages a pool of SQLite connections, transactions and schema creation."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._write_lock = threading.RLock()

    # ----- connection handling -------------------------------------------------
    def _create_connection(self):
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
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

    @staticmethod
    def _safe_rollback(conn):
        if conn is None:
            return
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection (used before restore and at shutdown)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- public API ----------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts (empty on error)."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("database query", f"{exc} | sql={sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def scalar(self, sql, params=()):
        """Return the first column of the first row, or 0 when nothing is found."""
        rows = self.execute_query(sql, params)
        if not rows:
            return 0
        value = list(rows[0].values())[0]
        return 0 if value is None else value

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and commit. Returns the affected row count (0 on error)."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except (sqlite3.Error, OSError) as exc:
                self._safe_rollback(conn)
                log_error("database update", f"{exc} | sql={sql}")
                return 0
            finally:
                if conn is not None:
                    self._release(conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive transaction.

        The transaction is committed on normal exit and rolled back on any error.
        Database failures are re-raised as DatabaseError.
        """
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except (sqlite3.Error, OSError) as exc:
                self._safe_rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(str(exc)) from exc
            except BaseException:
                self._safe_rollback(conn)
                raise
            finally:
                if conn is not None:
                    self._release(conn)

    def tx_query(self, conn, sql, params=()):
        """SELECT inside an open transaction. Raises sqlite3.Error on failure."""
        rows = conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def tx_update(self, conn, sql, params=()):
        """INSERT/UPDATE/DELETE inside an open transaction. Returns the row count."""
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def init_schema(self):
        """Create the user, book and user_book tables and the default administrator."""
        conn = None
        try:
            conn = self._create_connection()
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("INIT", "default administrator account created; change its password")
            conn.commit()
            return True
        except (sqlite3.Error, OSError) as exc:
            self._safe_rollback(conn)
            log_error("schema initialization", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_info(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        info = {}
        conn = None
        try:
            conn = self._create_connection()
            for name in TABLE_NAMES:
                rows = conn.execute(f"PRAGMA table_info({name})").fetchall()
                info[name] = [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("table info", str(exc))
        finally:
            if conn is not None:
                conn.close()
        return info


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Check the connection, create the tables and optionally print the structure."""
    connected = db_manager.test_connection()
    if verbose:
        print(f"Database file: {db_manager.db_path}")
    if not connected:
        if verbose:
            print("[FAILED] Could not connect to the database. Check the path in config/settings.py.")
        return False
    schema_ok = db_manager.init_schema()
    if verbose:
        if schema_ok:
            print("[OK] Database connection established.")
        else:
            print("[FAILED] Table creation failed. See logs/system.log for details.")
        for name, columns in db_manager.get_table_info().items():
            count = db_manager.scalar(f"SELECT COUNT(*) AS value FROM {name}")
            print(f"[OK] Table '{name}' is accessible ({count} record(s)).")
            for column in columns:
                pk = " PRIMARY KEY" if column.get("pk") else ""
                print(f"       - {column['name']} {column['type']}{pk}")
    return connected and schema_ok


# Creating the PRD tables happens automatically when this module is imported.
try:
    db_manager.init_schema()
except Exception as _init_exc:  # pragma: no cover - defensive startup guard
    log_error("module import", str(_init_exc))
