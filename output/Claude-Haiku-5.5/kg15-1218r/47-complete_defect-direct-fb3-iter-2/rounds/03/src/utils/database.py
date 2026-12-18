"""SQLite data access layer with a simple connection pool and transaction support."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import BUSINESS_CONFIG, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised for database failures. The user_message is safe to show to users."""

    def __init__(self, user_message, detail=""):
        super().__init__(user_message)
        self.user_message = user_message
        self.detail = detail


# Table definitions follow the PRD data model (adapted to SQLite types).
USER_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,      -- Student ID
    Name VARCHAR(20) NOT NULL,              -- Name
    Password VARCHAR(32) NOT NULL,          -- Password (MD5 encrypted)
    IsAdmin INT DEFAULT 0,                  -- 0: Regular User, 1: Administrator
    tel VARCHAR(30),                        -- Contact information
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
"""

BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS book (
    BookName VARCHAR(30) NOT NULL,          -- Book title
    BookId CHAR(30) PRIMARY KEY,            -- Book ID
    Auth VARCHAR(20) NOT NULL,              -- Author
    Category VARCHAR(10),                   -- Category
    Publisher VARCHAR(30),                  -- Publisher
    PublishTime DATE,                       -- Publication time
    NumStorage INT DEFAULT 0,               -- Stock quantity
    NumCanBorrow INT DEFAULT 0,             -- Available for loan
    NumBookinged INT DEFAULT 0,             -- Number of reservations
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumStorage >= 0),
    CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
    CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
)
"""

USER_BOOK_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS user_book (
    Id INTEGER PRIMARY KEY AUTOINCREMENT,  -- Surrogate key for each circulation record
    StudentId CHAR(20) NOT NULL,            -- Student ID
    BookId CHAR(30) NOT NULL,               -- Book ID
    BorrowTime DATE NOT NULL,               -- Borrow time
    ReturnTime DATE,                        -- Return time
    BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),  -- 0 returned, 1 borrowed
    BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),     -- reservation queue position
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
)
"""

INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
)

SCHEMA_STATEMENTS = (USER_TABLE_SQL, BOOK_TABLE_SQL, USER_BOOK_TABLE_SQL) + INDEX_SQL
REQUIRED_TABLES = ("user", "book", "user_book")


class DatabaseManager:
    """Manages SQLite connections (pooled), single statements and ACID transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=BUSINESS_CONFIG["db_pool_size"])
        self._pool_path = self.db_path

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------
    def _open_connection(self, path=None):
        path = path or self.db_path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=BUSINESS_CONFIG["db_busy_timeout_seconds"],
            check_same_thread=False,
            isolation_level=None,  # autocommit unless BEGIN is issued explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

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

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool_path = self.db_path
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = None
        if conn is None:
            try:
                conn = self._open_connection()
            except (sqlite3.Error, OSError) as exc:
                log_error("db_connect", str(exc))
                raise DatabaseError(
                    "Unable to connect to the database. Please check the database file and its permissions.",
                    str(exc),
                ) from exc
        return conn

    def _release(self, conn, healthy=True):
        if healthy:
            with self._lock:
                if self._pool_path == self.db_path and not self._pool.full():
                    try:
                        self._pool.put_nowait(conn)
                        return
                    except queue.Full:
                        pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close all pooled connections (used before backup restore and at shutdown)."""
        with self._lock:
            self._close_pool_locked()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("db_query", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database error occurred while reading data.", str(exc)) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("db_update", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database error occurred while saving data.", str(exc)) from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Yields a connection; use query_on/update_on with it.

        Any exception inside the block rolls back all changes and is re-raised
        (sqlite errors are converted to DatabaseError).
        """
        with self._lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._safe_rollback(conn)
                    raise
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._safe_rollback(conn)
                log_error("db_transaction", str(exc))
                raise DatabaseError("A database error occurred. The operation was rolled back.", str(exc)) from exc
            finally:
                self._release(conn)

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @staticmethod
    def query_on(conn, sql, params=()):
        """Run a SELECT inside a transaction connection."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def update_on(conn, sql, params=()):
        """Run an INSERT/UPDATE/DELETE inside a transaction connection. Returns rowcount."""
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = self._open_connection(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table):
        """Return column metadata (PRAGMA table_info) for a known table name."""
        if table not in REQUIRED_TABLES:
            raise ValueError("Unknown table name.")
        return self.execute_query(f"PRAGMA table_info({table})")

    def create_schema(self):
        """Create all PRD tables and indexes if they are missing."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Check the connection, create missing tables, and report status. Returns True if ready."""
    if verbose:
        print("Checking database connection...")
    if not db_manager.test_connection():
        if verbose:
            print(f"[ERROR] Cannot connect to the SQLite database at {db_manager.db_path}")
        return False
    try:
        db_manager.create_schema()
    except DatabaseError as exc:
        if verbose:
            print(f"[ERROR] Schema creation failed: {exc.user_message}")
        return False

    ok = True
    for table in REQUIRED_TABLES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            columns = db_manager.get_table_structure(table)
        except DatabaseError as exc:
            ok = False
            if verbose:
                print(f"[ERROR] Table '{table}' is not accessible: {exc.user_message}")
            continue
        if verbose:
            print(f"[OK] Table '{table}' is accessible ({count} rows)")
            for col in columns:
                pk = " PRIMARY KEY" if col["pk"] else ""
                print(f"       - {col['name']} {col['type']}{pk}")
    if verbose:
        if ok:
            print(f"[OK] Database ready: {db_manager.db_path}")
        else:
            print("[WARNING] Database initialised with errors; some features may be unavailable.")
    log_system_event("database_init", f"path={db_manager.db_path} ready={ok}")
    return ok


try:
    init_database(verbose=False)
except Exception as _init_exc:  # Never let initialisation crash the import.
    log_error("database_init", repr(_init_exc))
