"""SQLite database access: connection pooling, transactions and schema initialisation."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (CONNECTION_POOL_SIZE, DB_TIMEOUT_SECONDS, DEFAULT_ADMIN_ID,
                             DEFAULT_ADMIN_PASSWORD, FILE_PATHS)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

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
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Manages a pool of SQLite connections and provides transactional helpers."""

    def __init__(self, db_path=None, pool_size=CONNECTION_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self.write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_guard = threading.Lock()
        self._pool_db_path = self.db_path

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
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
        with self._pool_guard:
            if self._pool_db_path != self.db_path:
                self._drain_pool()
                self._pool_db_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it to the pool."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT with rollback on error."""
        with self.write_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name.
        Database errors are logged and an empty list is returned (the program keeps running)."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE inside a transaction. Returns affected row count.
        Database errors are raised so callers can report them."""
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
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

    def describe_tables(self):
        """Return the column structure of the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result


def init_database(create_default_admin=False):
    """Create the PRD tables if they are missing.

    When create_default_admin is True (used by the application at startup), a default
    administrator account is created if no administrator exists yet.
    """
    try:
        created_admin = False
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            if create_default_admin:
                admin_count = conn.execute(
                    "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                if admin_count == 0 and conn.execute(
                        "SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone() is None:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                        "VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)))
                    created_admin = True
        log_system_event("DATABASE_INIT", f"Database initialised at {db_manager.db_path}")
        if created_admin:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                  f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after logging in.")
        return True
    except sqlite3.Error as exc:
        log_error("DATABASE_INIT", str(exc))
        print("Database initialisation failed. Check the data directory and file permissions.")
        return False


db_manager = DatabaseManager()

# Create PRD tables on import, as required by the interface (no default account on import).
init_database(create_default_admin=False)
