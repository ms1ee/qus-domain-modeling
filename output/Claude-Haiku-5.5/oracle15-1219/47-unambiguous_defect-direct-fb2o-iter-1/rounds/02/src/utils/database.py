"""SQLite database access layer with a connection pool, transactions and helpers.

Importing this module creates the PRD tables (user, book, user_book) when they are missing
and ensures a default administrator account exists.
"""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails in a controlled way."""


class TransactionAbort(Exception):
    """Raised inside a transaction block to roll back and show a user-facing message."""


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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Manages a pool of SQLite connections. Connections run in autocommit mode;
    multi-statement work uses explicit BEGIN IMMEDIATE transactions for locking."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._created = 0
        self._lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _open_connection(self, path):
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

    def _reserve_slot(self):
        with self._lock:
            if self._created < DB_POOL_SIZE:
                self._created += 1
                return True
            return False

    def _free_slot(self):
        with self._lock:
            self._created -= 1

    def _acquire(self):
        path = self.db_path
        try:
            conn_path, conn = self._pool.get_nowait()
        except queue.Empty:
            conn_path, conn = None, None
        if conn is not None:
            if conn_path == path:
                return path, conn
            conn.close()
            self._free_slot()
        if self._reserve_slot():
            try:
                return path, self._open_connection(path)
            except (sqlite3.Error, OSError) as exc:
                self._free_slot()
                raise DatabaseError(f"Cannot open database: {exc}") from exc
        try:
            conn_path, conn = self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("Database connection pool is exhausted; please retry.") from exc
        if conn_path == path:
            return path, conn
        conn.close()
        try:
            return path, self._open_connection(path)
        except (sqlite3.Error, OSError) as exc:
            self._free_slot()
            raise DatabaseError(f"Cannot open database: {exc}") from exc

    def _release(self, path, conn):
        if path != self.db_path:
            conn.close()
            self._free_slot()
            return
        try:
            self._pool.put_nowait((path, conn))
        except queue.Full:
            conn.close()
            self._free_slot()

    @contextmanager
    def _connection(self):
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows keyed by column name."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError("Database query failed.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode. Returns the affected row count."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql.strip()[:120]}")
            raise DatabaseError("Database update failed.") from exc

    @contextmanager
    def transaction(self):
        """Yield a connection inside a BEGIN IMMEDIATE transaction.
        Commits on success, rolls back on any exception."""
        path, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                _safe_rollback(conn)
                raise
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            _safe_rollback(conn)
            log_error("transaction", str(exc))
            raise DatabaseError("Transaction failed and was rolled back.") from exc
        finally:
            self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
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

    def get_table_info(self, table_name):
        """Return column metadata (name, type, pk...) for one of the PRD tables."""
        if table_name not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def initialize(self):
        """Create the PRD tables if missing and ensure a default administrator exists."""
        try:
            ensure_directories()
            with self._connection() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                if admins == 0:
                    conn.execute(
                        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                        "VALUES (?, ?, ?, 1, NULL)",
                        (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                    )
                    conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                    log_system_event("default_admin_ready", f"student_id={DEFAULT_ADMIN_ID}")
            log_system_event("database_initialized", self.db_path)
            return True
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("database_init", str(exc))
            return False


def _safe_rollback(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


# ----- helpers for code running inside a transaction ----------------------
def query_on(conn, sql, params=()):
    """Run a SELECT on an existing transaction connection and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def update_on(conn, sql, params=()):
    """Run an INSERT/UPDATE/DELETE on an existing transaction connection."""
    return conn.execute(sql, tuple(params)).rowcount


def count_active_loans(conn, student_id):
    """Number of books currently borrowed (not returned) by a student."""
    rows = query_on(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,))
    return int(rows[0]["c"]) if rows else 0


def compact_reservation_queue(conn, book_id):
    """Renumber a book's reservation queue as 1..n and keep NumBookinged in sync."""
    rows = query_on(
        conn,
        "SELECT StudentId, BookingState FROM user_book WHERE BookId = ? AND BookingState > 0 "
        "ORDER BY BookingState",
        (book_id,),
    )
    for position, row in enumerate(rows, start=1):
        if row["BookingState"] != position:
            update_on(conn, "UPDATE user_book SET BookingState = ? WHERE StudentId = ? AND BookId = ?",
                      (position, row["StudentId"], book_id))
    update_on(conn, "UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))


# ----- module-level singleton and initialization --------------------------
db_manager = DatabaseManager()


def init_database(verbose=False):
    """Create PRD tables if missing. Returns True on success."""
    ok = db_manager.initialize()
    if verbose:
        print("Database initialized." if ok else "Database initialization failed; see logs/system.log.")
    return ok


def report_database_status():
    """Print connection status, table accessibility and table structure. Returns True if healthy."""
    print("\n[Database] Checking connection...")
    print(f"  Mode: SQLite    File: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  Status: FAILED to connect to the database. Check file permissions and path.")
        return False
    print("  Status: connected")
    healthy = True
    for table in TABLE_NAMES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        except DatabaseError:
            print(f"  Table '{table}': NOT accessible")
            healthy = False
            continue
        print(f"  Table '{table}': accessible ({count} rows)")
        for column in db_manager.get_table_info(table):
            flag = "PK" if column.get("pk") else ""
            print(f"      {column['name']:<14} {str(column.get('type') or ''):<14} {flag}")
    return healthy


init_database()
