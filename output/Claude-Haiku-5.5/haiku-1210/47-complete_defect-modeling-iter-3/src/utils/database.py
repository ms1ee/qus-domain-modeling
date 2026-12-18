"""SQLite database access with a connection pool, transactions and error handling."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised for any database failure that should be reported to the user."""


USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,          -- Student ID
    Name VARCHAR(20) NOT NULL,                  -- Name
    Password VARCHAR(32) NOT NULL,              -- Password (MD5 hash)
    IsAdmin INT DEFAULT 0,                      -- 0: Regular User, 1: Administrator
    tel VARCHAR(30),                            -- Contact information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,              -- Book title
    BookId CHAR(30) PRIMARY KEY,                -- Book ID
    Auth VARCHAR(20) NOT NULL,                  -- Author
    Category VARCHAR(10),                       -- Category
    Publisher VARCHAR(30),                      -- Publisher
    PublishTime DATE,                           -- Publication time
    NumStorage INT DEFAULT 0,                   -- Total stock quantity
    NumCanBorrow INT DEFAULT 0,                 -- Available for loan
    NumBookinged INT DEFAULT 0,                 -- Number of reservations
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    LoanId INTEGER PRIMARY KEY AUTOINCREMENT,  -- Surrogate key for a circulation record
    StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,                   -- Borrow time
    ReturnTime DATE,                            -- Return time
    BorrowState INTEGER DEFAULT 0,              -- 0: Returned, 1: Borrowed
    BookingState INTEGER DEFAULT 0,             -- 0: Not reserved, >0: queue position
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

TABLE_SCHEMAS = {
    "user": USER_TABLE_SQL,
    "book": BOOK_TABLE_SQL,
    "user_book": USER_BOOK_TABLE_SQL,
}


class _PooledConnection:
    """A pooled SQLite connection tagged with the database path it was opened for."""

    __slots__ = ("path", "conn")

    def __init__(self, path, conn):
        self.path = path
        self.conn = conn


class DatabaseManager:
    """Thread-safe connection pool with parameterised query helpers."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._idle = queue.Queue()
        self._pool_path = self.db_path
        self._created = 0

    # ----- connection pool -------------------------------------------------
    @staticmethod
    def _open(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN in transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close(pooled):
        try:
            pooled.conn.close()
        except sqlite3.Error:
            pass

    def _drain_pool(self):
        """Close all idle connections. Must be called with the lock held."""
        while True:
            try:
                pooled = self._idle.get_nowait()
            except queue.Empty:
                return
            self._created -= 1
            self._close(pooled)

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
            try:
                return self._idle.get_nowait()
            except queue.Empty:
                pass
            if self._created < DB_POOL_SIZE:
                pooled = _PooledConnection(self._pool_path, self._open(self._pool_path))
                self._created += 1
                return pooled
        return self._idle.get(timeout=DB_TIMEOUT_SECONDS)

    def _release(self, pooled):
        with self._lock:
            if pooled.path == self._pool_path:
                self._idle.put(pooled)
                return
            self._created -= 1
        self._close(pooled)

    @contextmanager
    def connection(self):
        """Borrow a connection from the pool and always return it."""
        try:
            pooled = self._acquire()
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError(
                "Unable to connect to the database. Please try again later."
            ) from exc
        try:
            yield pooled.conn
        finally:
            self._release(pooled)

    def close_all(self):
        """Close every idle pooled connection."""
        with self._lock:
            self._drain_pool()

    # ----- simple statements ----------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("update", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError("A database error occurred while saving data.") from exc

    # ----- transactions ----------------------------------------------------
    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Run a block inside an IMMEDIATE transaction (write lock acquired upfront)."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(
                    "A database error occurred. The operation was rolled back."
                ) from exc
            except BaseException:
                self._rollback(conn)
                raise

    @staticmethod
    def tx_query(conn, sql, params=()):
        """SELECT inside an open transaction."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def tx_update(conn, sql, params=()):
        """INSERT/UPDATE/DELETE inside an open transaction."""
        return conn.execute(sql, tuple(params)).rowcount

    # ----- schema and diagnostics -----------------------------------------
    def create_tables(self):
        """Create the PRD tables if they do not exist."""
        with self.transaction() as conn:
            for ddl in TABLE_SCHEMAS.values():
                conn.execute(ddl)

    def get_table_info(self, table):
        """Return the column definitions of a table (PRAGMA table_info)."""
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a brand-new connection to the current database file and run a probe."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Check the connection, create the PRD tables and print the table structures."""
    print(f"[Database] Opening SQLite database: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Database] Connection FAILED. Check the data directory permissions.")
        return False
    try:
        db_manager.create_tables()
    except DatabaseError as exc:
        print(f"[Database] Table initialisation failed: {exc}")
        return False
    print("[Database] Connection OK. Tables user, book and user_book are accessible.")
    if verbose:
        for table in TABLE_SCHEMAS:
            try:
                columns = db_manager.get_table_info(table)
            except DatabaseError as exc:
                print(f"[Database] Cannot read structure of {table}: {exc}")
                return False
            print(f"[Database] Table '{table}':")
            for col in columns:
                flags = []
                if col["pk"]:
                    flags.append("PRIMARY KEY")
                if col["notnull"]:
                    flags.append("NOT NULL")
                print(f"    - {col['name']:<14} {col['type'] or 'TEXT':<14} {' '.join(flags)}")
    log_system_event("database_init", f"path={db_manager.db_path}")
    return True


# Ensure the PRD tables exist as soon as this module is imported.
try:
    db_manager.create_tables()
except DatabaseError:
    pass  # reported by init_database()
