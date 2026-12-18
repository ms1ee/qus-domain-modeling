"""SQLite database access layer with connection pooling, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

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
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
    FOR EACH ROW BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END""",
    """CREATE TABLE IF NOT EXISTS book (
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
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
    FOR EACH ROW BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
    FOR EACH ROW BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
        WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
    END""",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool and explicit transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=POOL_SIZE)
        self._pool_path = db_path
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        conn = sqlite3.connect(
            self.db_path,
            check_same_thread=False,
            timeout=10,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool_locked(self):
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
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_pool_locked()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        with self._pool_lock:
            if self._pool_path == self.db_path:
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._drain_pool_locked()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return rows as dictionaries. Errors are logged and yield []."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("QUERY", str(exc))
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()) -> int:
        """Run a single write statement (auto-committed). Returns affected rows or -1 on error."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                return conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                log_error("UPDATE", str(exc))
                return -1
            finally:
                if conn is not None:
                    self._release(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Yields a cursor; commits on success, rolls back on any exception."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.cursor()
                yield cursor
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("CONNECTION", str(exc))
            return False

    def create_tables(self) -> bool:
        """Create the user, book and user_book tables if they are missing."""
        try:
            with self.transaction() as cursor:
                for statement in SCHEMA_STATEMENTS:
                    cursor.execute(statement)
            return True
        except sqlite3.Error as exc:
            log_error("INIT_DB", str(exc))
            return False

    def get_table_structure(self) -> dict:
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure


db_manager = DatabaseManager(FILE_PATHS["db_path"])


def ensure_default_admin() -> bool:
    """Create the default administrator account if it does not already exist."""
    result = db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    return result >= 0


def init_database() -> bool:
    """Create the PRD tables and the default administrator. Safe to call repeatedly."""
    if not db_manager.create_tables():
        return False
    ok = ensure_default_admin()
    if ok:
        log_system_event("INIT_DB", f"schema verified at {db_manager.db_path}")
    return ok


init_database()
