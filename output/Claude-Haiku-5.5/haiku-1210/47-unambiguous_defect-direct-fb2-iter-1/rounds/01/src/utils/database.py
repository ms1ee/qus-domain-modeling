"""SQLite database access layer: connection pool, transactions and schema management."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DATABASE_FILE, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,                 -- Student ID
        Name VARCHAR(20) NOT NULL,                         -- Name
        Password VARCHAR(32) NOT NULL,                     -- Password (MD5 hash)
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
        tel VARCHAR(30),                                   -- Contact information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,                     -- Book title
        BookId CHAR(30) PRIMARY KEY,                       -- Book ID
        Auth VARCHAR(20) NOT NULL,                         -- Author
        Category VARCHAR(10),                              -- Category
        Publisher VARCHAR(30),                             -- Publisher
        PublishTime DATE,                                  -- Publication date
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),       -- Stock quantity
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),   -- Available for loan
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),   -- Reservations
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,                    -- Student ID
        BookId CHAR(30) NOT NULL,                          -- Book ID
        BorrowTime DATE NOT NULL,                          -- Borrow time
        ReturnTime DATE,                                   -- Return time
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),  -- 0 returned, 1 borrowed
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),     -- 0 not reserved, >0 queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE ON UPDATE CASCADE
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book (StudentId, BorrowState)",
)

TABLE_NAMES = ("user", "book", "user_book")


def _translate_error(operation, exc):
    """Log a database exception and return a friendly DatabaseError."""
    log_error(f"database.{operation}", str(exc))
    return DatabaseError("A database error occurred. The operation was not completed.")


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _rollback(conn):
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class Transaction:
    """A handle to an open transaction. All statements run on the same connection."""

    def __init__(self, connection):
        self._connection = connection

    def query(self, sql, params=()):
        try:
            cursor = self._connection.execute(sql, tuple(params))
            try:
                return [dict(row) for row in cursor.fetchall()]
            finally:
                cursor.close()
        except sqlite3.Error as exc:
            raise _translate_error("transaction.query", exc) from exc

    def query_one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        try:
            cursor = self._connection.execute(sql, tuple(params))
            rowcount = cursor.rowcount
            cursor.close()
            return rowcount
        except sqlite3.Error as exc:
            raise _translate_error("transaction.execute", exc) from exc


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, db_path=DATABASE_FILE, pool_size=DB_POOL_SIZE, timeout=DB_TIMEOUT_SECONDS):
        self._db_path = os.path.abspath(db_path)
        self._pool_size = pool_size
        self._timeout = timeout
        self._pool = queue.LifoQueue()
        self._lock = threading.RLock()

    # ----- configuration -----
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        absolute = os.path.abspath(value)
        with self._lock:
            if absolute != self._db_path:
                self._close_pool()
                self._db_path = absolute

    # ----- pool management -----
    def _connect(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        conn = sqlite3.connect(path, timeout=self._timeout, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._lock:
            path = self._db_path
            while True:
                try:
                    pooled_path, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                if pooled_path == path:
                    return path, conn
                _safe_close(conn)
        try:
            return path, self._connect(path)
        except (sqlite3.Error, OSError) as exc:
            raise _translate_error("connect", exc) from exc

    def _release(self, path, conn, healthy):
        with self._lock:
            if healthy and path == self._db_path and self._pool.qsize() < self._pool_size:
                self._pool.put_nowait((path, conn))
                return
        _safe_close(conn)

    def _close_pool(self):
        with self._lock:
            while True:
                try:
                    _, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                _safe_close(conn)

    def close_all(self):
        """Close every pooled connection."""
        self._close_pool()

    @contextlib.contextmanager
    def _connection(self):
        path, conn = self._acquire()
        healthy = True
        try:
            yield conn
        except sqlite3.Error:
            healthy = False
            raise
        finally:
            self._release(path, conn, healthy)

    # ----- public API -----
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dict rows."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                try:
                    return [dict(row) for row in cursor.fetchall()]
                finally:
                    cursor.close()
        except sqlite3.Error as exc:
            raise _translate_error("query", exc) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns the row count."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                rowcount = cursor.rowcount
                cursor.close()
                return rowcount
        except sqlite3.Error as exc:
            raise _translate_error("update", exc) from exc

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically. Rolls back if the block raises."""
        try:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield Transaction(conn)
                    conn.execute("COMMIT")
                except BaseException:
                    _rollback(conn)
                    raise
        except sqlite3.Error as exc:
            raise _translate_error("transaction", exc) from exc

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(self._db_path), exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=self._timeout)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("database.connection", str(exc))
            return False

    def create_schema(self):
        """Create the user, book and user_book tables and indexes if they are missing."""
        with self.transaction() as tx:
            for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
                tx.execute(statement)

    def describe_tables(self):
        """Return {table_name: [column info dict, ...]} for the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result


db_manager = DatabaseManager(DATABASE_FILE, DB_POOL_SIZE, DB_TIMEOUT_SECONDS)


def init_database(verbose=True):
    """Check the connection, create missing tables and optionally print the structure."""
    if not db_manager.test_connection():
        if verbose:
            print(f"[ERROR] Cannot connect to the SQLite database at {db_manager.db_path}")
        return False
    try:
        db_manager.create_schema()
        tables = db_manager.describe_tables()
    except DatabaseError:
        if verbose:
            print("[ERROR] Database initialisation failed. See logs/system.log for details.")
        return False
    if verbose:
        print(f"[OK] Connected to SQLite database: {db_manager.db_path}")
        for table, columns in tables.items():
            print(f"[OK] Table '{table}' is accessible with {len(columns)} column(s):")
            for col in columns:
                print(f"       {col['name']:<14} {col['type']:<14} PK={col['pk']} NOT NULL={col['notnull']}")
    return True


def _ensure_schema_on_import():
    try:
        db_manager.create_schema()
        log_system_event("DATABASE", f"schema ready at {db_manager.db_path}")
    except Exception as exc:  # The import itself must never crash the program.
        log_error("database.init", repr(exc))


_ensure_schema_on_import()
