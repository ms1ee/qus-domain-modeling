"""SQLite data-access layer: connection pool, parameterized queries, and transactions."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (DATABASE_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS,
                             DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                             DEFAULT_ADMIN_PASSWORD, ensure_directories)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

PRD_TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections and provides safe query helpers."""

    def __init__(self, db_path=DATABASE_PATH):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_lock = threading.Lock()
        self._generation = 0
        self._write_lock = threading.RLock()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._pool_lock:
            generation = self._generation
        while True:
            try:
                handle = self._pool.get_nowait()
            except queue.Empty:
                break
            if handle[0] == generation:
                return handle
            handle[1].close()
        return (generation, self._connect())

    def _release(self, handle):
        with self._pool_lock:
            current = self._generation
        if handle[0] == current:
            try:
                self._pool.put_nowait(handle)
                return
            except queue.Full:
                pass
        handle[1].close()

    def reset_pool(self):
        """Discard all pooled connections (used after path changes or restores)."""
        with self._pool_lock:
            self._generation += 1
        while True:
            try:
                handle = self._pool.get_nowait()
            except queue.Empty:
                break
            handle[1].close()

    def set_db_path(self, db_path):
        with self._write_lock:
            self.reset_pool()
            self.db_path = db_path

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        handle = None
        try:
            handle = self._acquire()
            cursor = handle[1].execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            return []
        finally:
            if handle is not None:
                self._release(handle)

    def scalar(self, sql, params=()):
        """Return the first column of the first row, or None."""
        rows = self.execute_query(sql, params)
        if not rows:
            return None
        return next(iter(rows[0].values()))

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns True on success."""
        handle = None
        try:
            handle = self._acquire()
            with self._write_lock:
                handle[1].execute(sql, tuple(params))
            return True
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            return False
        finally:
            if handle is not None:
                self._release(handle)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Commits on success, rolls back on any exception.

        Only use the yielded connection inside the block (no nested pool calls),
        so the write lock is never contended by the same database file.
        """
        handle = self._acquire()
        conn = handle[1]
        with self._write_lock:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._release(handle)

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table_name):
        """Return column information for one of the PRD tables."""
        if table_name not in PRD_TABLES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager(DATABASE_PATH)


def init_database():
    """Create the PRD tables if missing and seed a default administrator."""
    ensure_directories()
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        return False

    total_admins = db_manager.scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") or 0
    if total_admins == 0:
        seeded = db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        if seeded:
            log_system_event("seed_admin", f"default administrator '{DEFAULT_ADMIN_ID}' created")
    log_system_event("database_init", f"path={db_manager.db_path}")
    return True


init_database()
