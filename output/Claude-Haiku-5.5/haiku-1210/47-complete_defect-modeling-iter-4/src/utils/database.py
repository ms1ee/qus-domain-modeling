"""SQLite database access layer with connection pooling, transactions and schema setup."""
import contextlib
import queue
import sqlite3
import threading

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,                       -- Student ID
    Name VARCHAR(20) NOT NULL,                               -- Name
    Password VARCHAR(32) NOT NULL,                           -- Password (MD5 encrypted)
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),     -- 0: Regular User, 1: Administrator
    tel VARCHAR(30),                                         -- Contact Information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,          -- Creation Time
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP           -- Update Time
);
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,                           -- Book Title
    BookId CHAR(30) PRIMARY KEY,                             -- Book ID
    Auth VARCHAR(20) NOT NULL,                               -- Author
    Category VARCHAR(10),                                    -- Category
    Publisher VARCHAR(30),                                   -- Publisher
    PublishTime DATE,                                        -- Publication Time
    NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),    -- Stock Quantity
    NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),-- Available for Loan
    NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),-- Number of Reservations
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,              -- Surrogate key for each circulation record
    StudentId CHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
    BookId CHAR(30) NOT NULL REFERENCES book (BookId) ON DELETE CASCADE ON UPDATE CASCADE,
    BorrowTime DATE NOT NULL,                                -- Borrow Time
    ReturnTime DATE,                                         -- Return Time
    BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),   -- 0: Returned, 1: Borrowed
    BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),      -- Reservation queue position
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState);
"""

TABLES = ("user", "book", "user_book")


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query, update and transaction helpers."""

    def __init__(self, db_path, pool_size=settings.MAX_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = db_path
        self._lock = threading.RLock()

    def _create_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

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

    def close_all(self):
        """Close all pooled connections."""
        self._drain_pool()

    def execute_query(self, sql, params=()):
        """Run a SELECT (or PRAGMA) and return rows as dicts. Returns [] on database error."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("database_query", f"{exc} | sql={sql.strip()[:120]}")
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE and return the affected row count. Raises sqlite3.Error on failure."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("database_update", f"{exc} | sql={sql.strip()[:120]}")
            raise
        finally:
            self._release(conn)

    def execute_script(self, script):
        """Execute several SQL statements (used for schema creation)."""
        conn = self._acquire()
        try:
            conn.executescript(script)
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commit on success, roll back on error."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException as exc:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if isinstance(exc, sqlite3.Error):
                log_error("transaction", str(exc))
            raise
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and verify it responds."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False


db_manager = DatabaseManager(settings.DB_PATH)


def describe_tables():
    """Return the column structure of the user, book and user_book tables."""
    result = {}
    for table in TABLES:
        rows = db_manager.execute_query(f"PRAGMA table_info({table})")
        result[table] = [{"name": r["name"], "type": r["type"], "pk": bool(r["pk"])} for r in rows]
    return result


def init_database():
    """Create the PRD tables if missing and ensure a default administrator exists."""
    try:
        db_manager.execute_script(SCHEMA_SQL)
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if rows and rows[0]["c"] == 0:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (settings.DEFAULT_ADMIN_ID, "Administrator",
                 encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("init_database", "default administrator account created")
            print(f"Default administrator created (ID: {settings.DEFAULT_ADMIN_ID}). "
                  "Please change the default password.")
        log_system_event("init_database", f"schema ready at {db_manager.db_path}")
        return True
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        return False


init_database()
