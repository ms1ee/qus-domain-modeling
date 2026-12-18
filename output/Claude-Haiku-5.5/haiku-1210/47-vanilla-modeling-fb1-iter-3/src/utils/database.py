"""SQLite database access: connection pooling, transactions and schema management.

Importing this module creates the PRD tables (user, book, user_book) when they are missing.
"""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DB_TIMEOUT,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

DB_ERRORS = (sqlite3.Error, queue.Empty, OSError)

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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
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


def fetch(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def execute(conn, sql, params=()):
    """Run a statement on an open connection and return the affected row count."""
    return conn.execute(sql, tuple(params)).rowcount


def _open_connection(path):
    conn = sqlite3.connect(path, timeout=DB_TIMEOUT, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, path, size=POOL_SIZE):
        self.path = path
        self.size = size
        self._idle = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                conn = _open_connection(self.path)
                self._created += 1
                return conn
        return self._idle.get(timeout=DB_TIMEOUT)

    def release(self, conn):
        self._idle.put(conn)

    def close_all(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            with contextlib.suppress(sqlite3.Error):
                conn.close()


class DatabaseManager:
    """Gateway to the database. Uses parameterised queries only."""

    def __init__(self):
        self.db_path = FILE_PATHS["db_file"]
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
                self._pool = ConnectionPool(self.db_path)
                self._pool_path = self.db_path
            return self._pool

    def reset_pool(self):
        """Close all pooled connections (used before restoring a backup)."""
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
            self._pool = None
            self._pool_path = None

    @contextlib.contextmanager
    def connection(self):
        pool = self._get_pool()
        conn = pool.acquire()
        try:
            yield conn
        finally:
            pool.release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT; returns list of dicts keyed by column name ([] on failure)."""
        try:
            with self.connection() as conn:
                return fetch(conn, sql, params)
        except DB_ERRORS as exc:
            log_error("database_query", f"{exc} | SQL: {sql.strip()[:200]}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE; returns affected rows (-1 on failure)."""
        try:
            with self.connection() as conn:
                return execute(conn, sql, params)
        except DB_ERRORS as exc:
            log_error("database_update", f"{exc} | SQL: {sql.strip()[:200]}")
            return -1

    def run_transaction(self, func):
        """Run func(conn) inside BEGIN IMMEDIATE ... COMMIT; rolls back on any exception."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                result = func(conn)
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
            return result

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def ensure_schema(self):
        """Create the tables if missing and seed the default administrator."""
        try:
            with self.connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                count = fetch(conn, "SELECT COUNT(*) AS c FROM user")[0]["c"]
                if count == 0:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
                    log_system_event("seed_admin", f"Default administrator '{DEFAULT_ADMIN_ID}' created")
            return True
        except DB_ERRORS as exc:
            log_error("schema_init", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Check the connection, ensure the schema and print table structure information."""
    print("=== Database initialization ===")
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Cannot connect to the database file.")
        return False
    print("[OK] Database connection established.")
    if not db_manager.ensure_schema():
        print("[ERROR] Cannot create or verify the database schema.")
        return False
    for table in TABLE_NAMES:
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        if not rows:
            print(f"[ERROR] Cannot access table '{table}'.")
            return False
        print(f"[OK] Table '{table}' is accessible ({rows[0]['c']} rows).")
        for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
            pk_flag = " PK" if column["pk"] else ""
            print(f"       - {column['name']:<14} {column['type']:<14}{pk_flag}")
    admin = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
    if admin and admin[0]["Password"] == encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD):
        print(f"[WARNING] The default administrator '{DEFAULT_ADMIN_ID}' still uses the default password. Change it after login.")
    print("=== Database ready ===\n")
    return True


def _bootstrap_schema():
    db_manager.ensure_schema()


_bootstrap_schema()
