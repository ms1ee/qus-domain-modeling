"""SQLite connection pool, parameterised query helpers, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS, ensure_directories
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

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
        BookName VARCHAR(30) NOT NULL,
        BookId VARCHAR(30) PRIMARY KEY,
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId VARCHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
)


def _friendly_message(exc):
    if isinstance(exc, sqlite3.IntegrityError):
        return "The operation violates a data constraint (duplicate ID or inventory limit)."
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
        return "The database is busy. Please try again shortly."
    return "A database error occurred. Please try again."


def _ensure_parent_dir(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def _fetch(conn, sql, params):
    cursor = conn.execute(sql, tuple(params))
    try:
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
    finally:
        cursor.close()
    return [dict(zip(columns, row)) for row in rows]


class Transaction:
    """Handle passed to code running inside db_manager.transaction()."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        return _fetch(self._conn, sql, params)

    def update(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        rowcount = cursor.rowcount
        cursor.close()
        return rowcount


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._lock = threading.RLock()
        self._pool = queue.Queue()
        self._pool_path = None

    # ----- connection pool -------------------------------------------------
    def _open(self):
        try:
            _ensure_parent_dir(self.db_path)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS,
                                   check_same_thread=False, isolation_level=None)
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", f"cannot open {self.db_path}: {exc}")
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        return self._open()

    def _release(self, conn, healthy=True):
        if conn is None:
            return
        with self._lock:
            if healthy and self._pool_path == self.db_path and self._pool.qsize() < self.pool_size:
                self._pool.put(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_pool_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        """Close every pooled connection (used on shutdown and before restores)."""
        with self._lock:
            self._close_pool_locked()
            self._pool_path = None

    # ----- statements ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn = None
        healthy = True
        try:
            conn = self._acquire()
            return _fetch(conn, sql, params)
        except sqlite3.Error as exc:
            healthy = False
            log_error("DB_QUERY", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._release(conn, healthy)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement (auto-committed). Returns the row count."""
        conn = None
        healthy = True
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            rowcount = cursor.rowcount
            cursor.close()
            return rowcount
        except sqlite3.Error as exc:
            healthy = False
            log_error("DB_UPDATE", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._release(conn, healthy)

    @contextlib.contextmanager
    def transaction(self):
        """Run several statements atomically. Any exception rolls the transaction back."""
        conn = None
        healthy = True
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield Transaction(conn)
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    healthy = False
                raise
        except sqlite3.Error as exc:
            healthy = False
            log_error("DB_TRANSACTION", f"{exc}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._release(conn, healthy)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            _ensure_parent_dir(self.db_path)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", f"connection test failed: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}


db_manager = DatabaseManager()


def describe_tables():
    """Print the structure of the user, book and user_book tables."""
    try:
        structure = db_manager.get_table_structure()
    except DatabaseError as exc:
        print(f"  Could not read table structure: {exc}")
        return False
    for table, columns in structure.items():
        print(f"  Table '{table}' ({len(columns)} columns):")
        for col in columns:
            not_null = " NOT NULL" if col.get("notnull") else ""
            pk = " PRIMARY KEY" if col.get("pk") else ""
            col_type = col.get("type") or "TEXT"
            print(f"    - {col['name']:<14} {col_type:<14}{not_null}{pk}")
    return True


def init_database(verbose=True):
    """Create the PRD tables when missing and verify they are accessible. Returns True on success."""
    ensure_directories()
    connected = db_manager.test_connection()
    if verbose:
        status = "OK" if connected else "FAILED"
        print(f"Database connection ({db_manager.db_path}): {status}")
    if not connected:
        return False
    try:
        for statement in SCHEMA_STATEMENTS:
            db_manager.execute_update(statement)
        if verbose:
            for table in TABLE_NAMES:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
                print(f"  Table '{table}' is accessible ({count} rows).")
    except DatabaseError as exc:
        if verbose:
            print(f"Database initialisation failed: {exc}")
        return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    if verbose:
        describe_tables()
    return True


# Create the PRD tables on import (silently) so that the modules can be used directly.
init_database(verbose=False)
