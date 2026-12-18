"""SQLite access layer: connection pooling, transactions, schema creation and diagnostics."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_SETTINGS, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database query or update cannot be completed."""


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite manager with a small connection pool and explicit transactions."""

    def __init__(self, db_path):
        self._db_path = db_path
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._pool_size = DATABASE_SETTINGS["pool_size"]
        self._timeout = DATABASE_SETTINGS["timeout"]

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._pool_lock:
            if value != self._db_path:
                self._db_path = value
                self._close_pool_locked()

    def _open_connection(self, path):
        conn = sqlite3.connect(path, timeout=self._timeout, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _safe_close(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_pool_locked(self):
        if self._pool is not None:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                self._safe_close(conn)
        self._pool = None
        self._pool_path = None

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._close_pool_locked()

    def _acquire(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self._db_path:
                self._close_pool_locked()
                self._pool = queue.Queue(maxsize=self._pool_size)
                self._pool_path = self._db_path
            path = self._pool_path
            pool = self._pool
        try:
            return pool.get_nowait(), path
        except queue.Empty:
            return self._open_connection(path), path

    def _release(self, conn, path):
        with self._pool_lock:
            if self._pool is not None and self._pool_path == path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        self._safe_close(conn)

    @contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of a block."""
        conn, path = self._acquire()
        try:
            yield conn
        finally:
            if conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            self._release(conn, path)

    @contextmanager
    def transaction(self):
        """Run a block atomically. Commits on success, rolls back on any exception."""
        with self._write_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
                else:
                    try:
                        conn.execute("COMMIT")
                    except sqlite3.Error:
                        if conn.in_transaction:
                            conn.execute("ROLLBACK")
                        raise

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("QUERY", f"{exc} | SQL: {sql}")
            raise DatabaseError(str(exc)) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns the affected row count."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                log_error("UPDATE", f"{exc} | SQL: {sql}")
                raise DatabaseError(str(exc)) from exc

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=self._timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                self._safe_close(conn)

    def initialize_schema(self):
        """Create the PRD tables and indexes when missing and ensure a default administrator exists."""
        admin_hash = encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
                conn.execute(statement)
            admins = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
            if admins == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", admin_hash),
                )
                log_system_event("SCHEMA", "default administrator account created")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def _bootstrap():
    try:
        db_manager.initialize_schema()
    except Exception as exc:  # the program must still start and report the problem
        log_error("DB_INIT", repr(exc))


_bootstrap()


def init_database():
    """Check the connection, make sure the tables exist and print their structure."""
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection status: FAILED (check the data directory and file permissions).")
        return False
    try:
        db_manager.initialize_schema()
        print("Database connection status: OK")
        for table in TABLE_NAMES:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            print(f"Table '{table}':")
            for col in columns:
                marker = " (PK)" if col["pk"] else ""
                print(f"   - {col['name']:<14} {str(col['type']):<14}{marker}")
        rows = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if rows and rows[0]["Password"] == encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD):
            print(f"NOTE: default administrator '{DEFAULT_ADMIN_ID}' still uses the default password. Change it.")
        return True
    except (DatabaseError, sqlite3.Error) as exc:
        log_error("DB_INIT", str(exc))
        print("Database initialization failed; see logs/system.log for details.")
        return False
