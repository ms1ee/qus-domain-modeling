"""SQLite database access: connection pooling, parameterised queries, transactions and schema setup."""
import contextlib
import os
import sqlite3
import threading

from config.settings import (
    DB_BUSY_TIMEOUT_SECONDS,
    DB_CONNECTION_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_STATEMENTS = {
    "user": """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
    Name VARCHAR(20) NOT NULL,              -- Name
    Password VARCHAR(32) NOT NULL,          -- Password (MD5 encrypted)
    IsAdmin INTEGER DEFAULT 0,              -- 0: Regular User, 1: Administrator
    tel VARCHAR(30),                        -- Contact information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)""",
    "book": """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,          -- Book title
    BookId CHAR(30) PRIMARY KEY,            -- Book ID
    Auth VARCHAR(20) NOT NULL,              -- Author
    Category VARCHAR(10),                   -- Category
    Publisher VARCHAR(30),                  -- Publisher
    PublishTime DATE,                       -- Publication time
    NumStorage INTEGER DEFAULT 0,           -- Total copies owned (stock quantity)
    NumCanBorrow INTEGER DEFAULT 0,         -- Copies currently available for loan
    NumBookinged INTEGER DEFAULT 0,         -- Number of reservations in the queue
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)""",
    "user_book": """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(10) NOT NULL,            -- Student ID
    BookId CHAR(30) NOT NULL,               -- Book ID
    BorrowTime DATE NOT NULL,               -- Borrow time
    ReturnTime DATE,                        -- Return time
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),  -- 0: returned, 1: borrowed
    BookingState INTEGER DEFAULT 0,         -- 0: not reserved, >0: queue position
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user(StudentId),
    FOREIGN KEY (BookId) REFERENCES book(BookId)
)""",
}

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]


class _Transaction:
    """Helper giving query/update access on the connection that owns the open transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path, pool_size=DB_CONNECTION_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._lock = threading.RLock()
        self._idle = []

    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_BUSY_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            if self._idle:
                return self._idle.pop()
        return self._open_connection()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            pass
        with self._lock:
            if len(self._idle) < self.pool_size:
                self._idle.append(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection (used when the database file changes)."""
        with self._lock:
            connections, self._idle = self._idle, []
        for conn in connections:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts (column name -> value)."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement (auto-committed). Returns True on success."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("update", f"{exc} | SQL: {sql}")
            return False
        finally:
            if conn is not None:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic block. Yields an object with query()/update(). Rolls back and re-raises on error."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield _Transaction(conn)
            conn.execute("COMMIT")
        except BaseException as exc:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            log_error("transaction", f"rolled back: {exc}")
            raise
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path, run a trivial query and close it."""
        conn = None
        try:
            conn = self._open_connection()
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", str(exc))
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def table_structure(self, table):
        """Return the column description rows of a table (PRAGMA table_info)."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def ensure_schema():
    """Create the user, book and user_book tables if missing and ensure a default administrator exists."""
    created = True
    for name, statement in TABLE_STATEMENTS.items():
        if not db_manager.execute_update(statement):
            created = False
            log_error("schema", f"failed to create table {name}")
    for statement in INDEX_STATEMENTS:
        if not db_manager.execute_update(statement):
            created = False

    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["c"] or 0) == 0:
        inserted = db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        if inserted:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                  f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after logging in.")
            log_system_event("default_admin", f"default administrator '{DEFAULT_ADMIN_ID}' created")
    return created


def init_database(verbose=True):
    """Initialise the database, check the connection and optionally print the table structures."""
    schema_ok = ensure_schema()
    connected = db_manager.test_connection()
    if verbose:
        print("Database initialization")
        print(f"  Database file : {db_manager.db_path}")
        print(f"  Connection    : {'OK' if connected else 'FAILED'}")
        for table in TABLE_STATEMENTS:
            columns = db_manager.table_structure(table)
            if not columns:
                print(f"  Table '{table}': NOT AVAILABLE")
                continue
            print(f"  Table '{table}' ({len(columns)} columns):")
            for column in columns:
                pk = " PRIMARY KEY" if column.get("pk") else ""
                print(f"    - {column['name']:<14} {column['type']}{pk}")
    return bool(schema_ok and connected)
