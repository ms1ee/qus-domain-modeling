"""SQLite database access: connection pool, transactions and schema creation.

Importing this module creates the PRD tables (user, book, user_book) if they
are missing and seeds a default administrator account.
"""
import queue
import re
import sqlite3
import threading
from contextlib import contextmanager

from config import settings
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE ON UPDATE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_]+")


def tx_query(conn, sql, params=()):
    """Run a SELECT inside an open transaction and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def tx_one(conn, sql, params=()):
    """Return the first row as a dict inside a transaction, or None."""
    rows = tx_query(conn, sql, params)
    return rows[0] if rows else None


def tx_exec(conn, sql, params=()):
    """Run a write statement inside a transaction and return the row count."""
    return conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self._db_path = str(db_path or settings.SQLITE_DB_PATH)
        self._pool_size = int(pool_size or settings.DB_POOL_SIZE)
        self._pool = queue.Queue(maxsize=self._pool_size)
        self._pool_lock = threading.Lock()
        self._generation = 0

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        new_path = str(value)
        if new_path != self._db_path:
            self._db_path = new_path
            self.close_all()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        try:
            conn = sqlite3.connect(path, timeout=settings.DB_TIMEOUT_SECONDS,
                                   check_same_thread=False, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError(f"Cannot open database '{path}': {exc}") from exc

    def _acquire(self):
        with self._pool_lock:
            generation = self._generation
            path = self._db_path
        while True:
            try:
                pooled_generation, conn = self._pool.get_nowait()
            except queue.Empty:
                return generation, self._connect(path)
            if pooled_generation == generation:
                return generation, conn
            conn.close()

    def _release(self, generation, conn):
        with self._pool_lock:
            current = self._generation
        if generation != current:
            conn.close()
            return
        try:
            self._pool.put_nowait((generation, conn))
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection (used when the database file changes)."""
        with self._pool_lock:
            self._generation += 1
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- error helpers ---------------------------------------------------
    @staticmethod
    def _raise(context, exc):
        log_error("SQL", f"{context}: {exc}")
        raise DatabaseError(f"Database operation failed: {exc}") from exc

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        generation, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            rows = [dict(row) for row in cursor.fetchall()]
            cursor.close()
            return rows
        except sqlite3.Error as exc:
            self._raise(sql.strip()[:100], exc)
        finally:
            self._release(generation, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        generation, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            count = cursor.rowcount
            cursor.close()
            return count
        except sqlite3.Error as exc:
            self._raise(sql.strip()[:100], exc)
        finally:
            self._release(generation, conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside BEGIN IMMEDIATE ... COMMIT.

        Any exception rolls the whole block back. BEGIN IMMEDIATE takes the
        database write lock, preventing concurrent write conflicts.
        """
        generation, conn = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            self._raise("TRANSACTION", exc)
        finally:
            self._release(generation, conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("TEST_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_info(self, table_name):
        """Return column descriptions (PRAGMA table_info) for a table."""
        if not _IDENTIFIER_PATTERN.fullmatch(table_name or ""):
            raise DatabaseError("Invalid table name.")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def initialize(self):
        """Create the schema if missing and seed the default administrator."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = tx_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
            if admin_count == 0:
                existing = tx_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?",
                                  (settings.DEFAULT_ADMIN_ID,))
                if existing:
                    conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?",
                                 (settings.DEFAULT_ADMIN_ID,))
                else:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (settings.DEFAULT_ADMIN_ID, settings.DEFAULT_ADMIN_NAME,
                         encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)))
                log_system_event("DB_INIT", "default administrator account is available")
        return True


db_manager = DatabaseManager()


def init_database():
    """Create the PRD tables if needed. Returns True on success, False otherwise."""
    try:
        return db_manager.initialize()
    except DatabaseError:
        return False


init_database()
