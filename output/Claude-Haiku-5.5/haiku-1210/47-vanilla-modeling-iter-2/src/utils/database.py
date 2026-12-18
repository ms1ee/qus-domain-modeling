"""SQLite connection pool, transaction helper and schema initialisation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DATABASE_PATH,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    POOL_SIZE,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLES = ["user", "book", "user_book"]

SCHEMA_STATEMENTS = [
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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )""",
]

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_book_name ON book(BookName)",
    "CREATE INDEX IF NOT EXISTS idx_book_auth ON book(Auth)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to display."""


class DatabaseManager:
    def __init__(self, db_path=DATABASE_PATH, pool_size=POOL_SIZE, acquire_timeout=DB_TIMEOUT_SECONDS):
        self.db_path = db_path
        self.pool_size = pool_size
        self.acquire_timeout = acquire_timeout
        self._pool = None
        self._pool_lock = threading.Lock()

    def _connect(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.acquire_timeout,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None:
                os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
                pool = queue.Queue()
                for _ in range(self.pool_size):
                    pool.put(self._connect())
                self._pool = pool
            return self._pool

    def _acquire(self):
        try:
            pool = self._get_pool()
            return pool.get(timeout=self.acquire_timeout)
        except queue.Empty as exc:
            log_error("acquire", "connection pool exhausted")
            raise DatabaseError("The database is busy. Please try again later.") from exc
        except (sqlite3.Error, OSError) as exc:
            log_error("connect", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc

    def _release(self, conn):
        pool = self._pool
        if pool is None:
            conn.close()
        else:
            pool.put(conn)

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def reset_pool(self):
        """Close all pooled connections; new ones are opened on next use."""
        with self._pool_lock:
            if self._pool is not None:
                while True:
                    try:
                        self._pool.get_nowait().close()
                    except queue.Empty:
                        break
                    except sqlite3.Error:
                        pass
                self._pool = None

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database query failed. Please try again.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a data-changing statement in autocommit mode. Returns affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            raise DatabaseError("The database operation failed. No changes were made.") from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run several statements atomically. Takes a write lock with BEGIN IMMEDIATE."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                self._safe_rollback(conn)
                raise
            else:
                conn.execute("COMMIT")
        except sqlite3.Error as exc:
            self._safe_rollback(conn)
            log_error("transaction", str(exc))
            raise DatabaseError("The operation could not be completed; no changes were saved.") from exc
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables if missing and ensure a default admin exists."""
    try:
        for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
            db_manager.execute_update(statement)
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if rows[0]["c"] == 0:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("init_database", "default administrator account created")
        log_system_event("init_database", "schema verified")
        return True
    except DatabaseError:
        return False


def describe_schema():
    """Return {table: [(column, type, is_primary_key), ...]} for every PRD table."""
    schema = {}
    for table in TABLES:
        try:
            rows = db_manager.execute_query(f"PRAGMA table_info({table})")
            schema[table] = [(r["name"], r["type"], bool(r["pk"])) for r in rows]
        except DatabaseError:
            schema[table] = []
    return schema


try:
    init_database()
except Exception as _exc:  # never let start-up crash the import
    log_error("init_database", str(_exc))
