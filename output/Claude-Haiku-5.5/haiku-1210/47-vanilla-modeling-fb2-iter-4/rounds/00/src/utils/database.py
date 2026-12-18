"""SQLite database access layer with a connection pool, transactions and schema creation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.database_mode import db_mode_manager  # noqa: F401  (mode is reported at startup)
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,   -- Student ID
        Name VARCHAR(20) NOT NULL,           -- Name
        Password VARCHAR(32) NOT NULL,       -- Password (MD5 hash)
        IsAdmin INT DEFAULT 0,               -- 0: regular user, 1: administrator
        tel VARCHAR(30),                     -- Contact information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,       -- Book title
        BookId CHAR(30) PRIMARY KEY,         -- Book ID
        Auth VARCHAR(20) NOT NULL,           -- Author
        Category VARCHAR(10),                -- Category
        Publisher VARCHAR(30),               -- Publisher
        PublishTime DATE,                    -- Publication date
        NumStorage INT DEFAULT 0,            -- Stock quantity
        NumCanBorrow INT DEFAULT 0,          -- Available for loan
        NumBookinged INT DEFAULT 0,          -- Number of reservations
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,            -- Borrow / reservation date
        ReturnTime DATE,                     -- Return date
        BorrowState INT DEFAULT 0,           -- 0: returned, 1: borrowed
        BookingState INT DEFAULT 0,          -- 0: not reserved, >0: queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
)


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


class _Transaction:
    """Query helper bound to the connection of an open transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cur = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cur.fetchall()]

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=5):
        self.db_path = db_path or DATABASE_CONFIG["sqlite"]["path"]
        self._pool_size = pool_size
        self._pool_lock = threading.Lock()
        self.write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DATABASE_CONFIG["sqlite"]["timeout"],
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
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
        path = self.db_path
        with self._pool_lock:
            if self._pool_path != path:
                self._drain_pool()
                self._pool_path = path
            try:
                return self._pool.get_nowait(), path
            except queue.Empty:
                pass
        try:
            return self._connect(path), path
        except (sqlite3.Error, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError("Unable to connect to the database. Please check the database settings.") from exc

    def _release(self, conn, path):
        with self._pool_lock:
            if path == self._pool_path and not self._pool.full():
                self._pool.put_nowait(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections (used before restoring backups and at shutdown)."""
        with self._pool_lock:
            self._drain_pool()
            self._pool_path = None

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement with '?' placeholders. Returns a list of dicts."""
        conn, path = self._acquire()
        try:
            cur = conn.execute(sql, tuple(params))
            return [dict(row) for row in cur.fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc
        finally:
            self._release(conn, path)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the number of affected rows."""
        with self.write_lock:
            conn, path = self._acquire()
            try:
                return conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                log_error("update", f"{exc} | SQL: {sql}")
                raise DatabaseError("A database error occurred while saving data.") from exc
            finally:
                self._release(conn, path)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Yields an object with query() and update() methods.

        The transaction is committed when the block finishes normally and rolled
        back when an exception escapes the block.
        """
        with self.write_lock:
            conn, path = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield _Transaction(conn)
                except BaseException:
                    conn.execute("ROLLBACK")
                    raise
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError("A database error occurred. The operation was rolled back.") from exc
            finally:
                try:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self._release(conn, path)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = self._connect(self.db_path)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def describe_tables(self):
        """Return {table_name: [column_info_dict, ...]} for the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            try:
                result[table] = self.execute_query(f"PRAGMA table_info({table})")
            except DatabaseError:
                result[table] = []
        return result

    def initialize(self):
        """Create the PRD tables if missing and ensure a default administrator exists."""
        try:
            with self.write_lock:
                conn = self._connect(self.db_path)
                try:
                    for statement in SCHEMA_STATEMENTS:
                        conn.execute(statement)
                    admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins == 0:
                        conn.execute(
                            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                            "VALUES (?, ?, ?, 1, NULL)",
                            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                        )
                        log_system_event("INIT", "Default administrator account created")
                finally:
                    conn.close()
            log_system_event("INIT", f"Database initialised at {self.db_path}")
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("initialize", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Create the database tables. Returns True on success."""
    return db_manager.initialize()


try:
    db_manager.initialize()
except Exception as _exc:  # pragma: no cover - never let import-time failures crash the program
    log_error("import_init", str(_exc))
