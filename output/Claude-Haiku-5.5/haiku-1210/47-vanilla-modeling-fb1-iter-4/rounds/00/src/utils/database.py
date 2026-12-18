"""SQLite database access layer.

Provides a small connection pool, parameterised query helpers, and a
transaction context manager used by the service layer.
"""
import contextlib
import os
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

PRD_TABLES = ("user", "book", "user_book")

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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)


class DatabaseError(Exception):
    """Raised for database failures with a user-safe message."""


DB_ERRORS = (DatabaseError, sqlite3.Error)


class DatabaseManager:
    """Manages a pool of SQLite connections and write transactions."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._idle = []
        self._pool_guard = threading.Lock()
        self._write_lock = threading.RLock()

    def _connect(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        path = self.db_path
        with self._pool_guard:
            while self._idle:
                cached_path, conn = self._idle.pop()
                if cached_path == path:
                    return path, conn
                conn.close()
        return path, self._connect(path)

    def _release(self, path, conn):
        with self._pool_guard:
            if path == self.db_path and len(self._idle) < self._pool_size:
                self._idle.append((path, conn))
                return
        conn.close()

    def close_all(self):
        """Close all pooled idle connections."""
        with self._pool_guard:
            while self._idle:
                _, conn = self._idle.pop()
                conn.close()

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return rows as dicts."""
        path = None
        conn = None
        try:
            path, conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run a single write statement (auto-committed). Returns the row count."""
        with self._write_lock:
            path = None
            conn = None
            try:
                path, conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("DB_UPDATE", f"{exc} | sql={sql}")
                raise DatabaseError("A database error occurred while saving data.") from exc
            finally:
                if conn is not None:
                    self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive transaction.

        The transaction is committed on normal exit and rolled back on any exception.
        Use the yielded connection for every statement inside the block.
        """
        with self._write_lock:
            try:
                path, conn = self._acquire()
            except sqlite3.Error as exc:
                log_error("DB_CONNECT", str(exc))
                raise DatabaseError("Cannot connect to the database.") from exc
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
                self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current db_path. Returns True on success."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_schema(self):
        """Create PRD tables if missing and seed the default administrator."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            count = conn.execute("SELECT COUNT(*) AS n FROM user").fetchone()["n"]
            if count == 0:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, 1, NULL, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("INIT", "default administrator account created")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def _bootstrap_schema():
    try:
        db_manager.create_schema()
    except DB_ERRORS as exc:
        log_error("BOOTSTRAP", str(exc))


_bootstrap_schema()


def init_database():
    """Check the connection, ensure tables exist and print the table structures."""
    print("=== Database initialisation ===")
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Cannot connect to the database. Check the path and file permissions.")
        return False
    print("[OK] Connection established.")
    try:
        db_manager.create_schema()
    except DB_ERRORS:
        print("[ERROR] Could not create the database tables.")
        return False

    all_ok = True
    for table in PRD_TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
            print(f"[OK] Table '{table}' is accessible ({count} rows).")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                flag = " PRIMARY KEY" if column["pk"] else ""
                print(f"       - {column['name']:<14} {column['type']}{flag}")
        except DB_ERRORS:
            print(f"[ERROR] Table '{table}' is not accessible.")
            all_ok = False
    return all_ok
