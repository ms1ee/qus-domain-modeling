"""SQLite database access: connection pool, parameterised queries, transactions and schema setup."""
import os
import queue
import re
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS, POOL_SIZE
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

db_mode_manager.select_database_mode(prefer_sqlite=True)


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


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
        StudentId CHAR(10) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a SELECT on an open connection and return one dict or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    def __init__(self, db_path, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue()
        self._pool_path = db_path
        self._lock = threading.Lock()

    def _connect(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_pool_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        try:
            return self._connect(self.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("connect", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc

    def _release(self, conn):
        if conn is None:
            return
        with self._lock:
            if self._pool.qsize() < self.pool_size:
                self._pool.put(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            self._close_pool_locked()

    def execute_query(self, sql, params=()):
        """Execute a parameterised SELECT and return rows as dicts."""
        conn = self._acquire()
        try:
            return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Execute a parameterised INSERT/UPDATE/DELETE (auto-committed). Returns affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside a single IMMEDIATE transaction (commit on success, rollback on error)."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except Exception:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            else:
                conn.execute("COMMIT")
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(f"Database transaction failed: {exc}") from exc
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to the current db_path and check it responds."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_info(self, table_name):
        """Return column metadata for a table as a list of dicts."""
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", table_name):
            raise ValueError("Invalid table name.")
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager(db_mode_manager.db_path)


def init_database():
    """Create directories and the user, book and user_book tables if missing.
    Creates the default administrator account when no administrator exists.
    Returns True on success, False otherwise."""
    for key in ("data_dir", "log_dir", "charts_dir", "backup_dir", "export_dir"):
        try:
            os.makedirs(FILE_PATHS[key], exist_ok=True)
        except OSError as exc:
            log_error("init_database", f"Cannot create {FILE_PATHS[key]}: {exc}")
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
            if admin_count and admin_count["cnt"] == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("init_database", "Default administrator account created")
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        return False
    log_system_event("init_database", f"Database ready at {db_manager.db_path}")
    return True


try:
    init_database()
except Exception as exc:  # never crash on import
    log_error("init_database", f"Unexpected initialisation error: {exc!r}")
