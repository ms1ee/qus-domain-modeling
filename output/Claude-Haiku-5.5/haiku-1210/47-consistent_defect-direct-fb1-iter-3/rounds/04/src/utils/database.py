"""SQLite database access layer with a connection pool, transactions and table setup."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed; the message is safe to show to users."""


TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookRowId INTEGER PRIMARY KEY AUTOINCREMENT,
        BookName VARCHAR(30) NOT NULL,
        BookId CHAR(30) NOT NULL,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_book_bookid ON book(BookId)",
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookRowId INTEGER NOT NULL REFERENCES book(BookRowId),
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_bookid ON user_book(BookId)",
)


class DatabaseManager:
    """Thread-safe SQLite connection pool with query helpers and transactions."""

    POOL_SIZE = 5
    ACQUIRE_TIMEOUT = 10

    def __init__(self, db_path):
        self._pool = queue.Queue(maxsize=self.POOL_SIZE)
        self._lock = threading.Lock()
        self._created = 0
        self._db_path = db_path

    @property
    def db_path(self):
        """Path of the SQLite database file currently in use."""
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        # Pooled connections point at the old file, so they must be discarded.
        self.close_all()
        self._db_path = value

    def _new_connection(self):
        conn = sqlite3.connect(
            self._db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            can_create = self._created < self.POOL_SIZE
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._new_connection()
            except sqlite3.Error as exc:
                with self._lock:
                    self._created -= 1
                self._fail("connect", "connection open", exc)
        try:
            return self._pool.get(timeout=self.ACQUIRE_TIMEOUT)
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again shortly.")

    def _release(self, conn):
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def _fail(self, operation, sql, exc):
        log_error(f"database {operation}", f"{type(exc).__name__}: {exc} | sql={sql}")
        raise DatabaseError("A database error occurred. Please try again later.") from exc

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            self._fail("query", sql, exc)
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            self._fail("update", sql, exc)
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an atomic write transaction."""
        conn = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                self._fail("transaction", "BEGIN/COMMIT", exc)
            except BaseException:
                self._rollback(conn)
                raise
        finally:
            self._release(conn)

    def table_info(self, table):
        """Return the column definitions of a table (name, type, pk, ...)."""
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a new connection to the database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close_all(self):
        """Close all pooled connections."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database():
    """Create the PRD tables when missing and ensure a default administrator exists."""
    try:
        os.makedirs(os.path.dirname(db_manager.db_path), exist_ok=True)
        created_admin = False
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admins == 0:
                exists = conn.execute(
                    "SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
                ).fetchone()
                if exists is None:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
                    created_admin = True
        log_system_event("database_init", f"tables ready at {db_manager.db_path}")
        if created_admin:
            print(f"Created default administrator '{DEFAULT_ADMIN_ID}' with password "
                  f"'{DEFAULT_ADMIN_PASSWORD}'. Change this password after the first login.")
        return True
    except (OSError, DatabaseError) as exc:
        log_error("init_database", str(exc))
        print(f"Database initialization failed: {exc}")
        return False


db_mode_manager.select_database_mode(prefer_sqlite=True)
init_database()
