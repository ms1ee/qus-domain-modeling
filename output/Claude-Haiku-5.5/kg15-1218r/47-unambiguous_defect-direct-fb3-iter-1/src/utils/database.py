"""SQLite persistence layer: connection pool, transactions and schema creation.

Importing this module creates the PRD tables (user, book, user_book) when they
are missing and ensures a default administrator account exists.
"""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

PRIMARY_TABLES = ("user", "book", "user_book")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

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
);

CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
    BookId CHAR(30) NOT NULL REFERENCES book (BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId)
);

CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId);
CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId);
"""


class DatabaseError(RuntimeError):
    """Raised when a database connection cannot be obtained."""


def fetch_dicts(cursor):
    """Convert all rows of a cursor into a list of dictionaries."""
    return [dict(row) for row in cursor.fetchall()]


def query_one_tx(conn, sql, params=()):
    """Return the first row as a dict inside a transaction, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def scalar_tx(conn, sql, params=()):
    """Return the first column of the first row inside a transaction (0 if empty)."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row is not None and row[0] is not None else 0


def cancel_reservation_tx(conn, student_id, book_id, position):
    """Remove a user's reservation and shift the rest of the queue forward.

    Must be called inside a transaction.
    """
    conn.execute(
        "UPDATE user_book SET BookingState = 0, UpdateTime = CURRENT_TIMESTAMP "
        "WHERE StudentId = ? AND BookId = ?",
        (student_id, book_id),
    )
    conn.execute(
        "UPDATE user_book SET BookingState = BookingState - 1 "
        "WHERE BookId = ? AND BookingState > ?",
        (book_id, position),
    )
    conn.execute(
        "UPDATE book SET NumBookinged = NumBookinged - 1 "
        "WHERE BookId = ? AND NumBookinged > 0",
        (book_id,),
    )


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._max_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self._max_size)
        self._lock = threading.Lock()
        self._pool_path = self.db_path
        self._created = 0

    # ----- connection pool -------------------------------------------------

    def _create_connection(self, path):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            conn = sqlite3.connect(
                path, timeout=10, check_same_thread=False, isolation_level=None
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (OSError, sqlite3.Error) as exc:
            raise DatabaseError(f"Cannot open database: {exc}") from exc

    @staticmethod
    def _close_conn(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _drain_locked(self):
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_conn(conn)
            self._created -= 1

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_locked()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
            if self._created < self._max_size:
                conn = self._create_connection(self._pool_path)
                self._created += 1
                return (self._pool_path, conn)
        try:
            return self._pool.get(timeout=10)
        except queue.Empty:
            raise DatabaseError("Timed out waiting for a database connection.")

    def _release(self, item):
        path, conn = item
        with self._lock:
            if path != self._pool_path:
                self._close_conn(conn)
                self._created -= 1
                return
        try:
            self._pool.put_nowait(item)
        except queue.Full:
            self._close_conn(conn)
            with self._lock:
                self._created -= 1

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            self._drain_locked()

    # ----- public API ------------------------------------------------------

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries (empty on error)."""
        item = None
        try:
            item = self._acquire()
            cursor = item[1].execute(sql, tuple(params))
            return fetch_dicts(cursor)
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("database_query", f"{exc} | sql={' '.join(sql.split())[:150]}")
            return []
        finally:
            if item is not None:
                self._release(item)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns True on success, False on error."""
        item = None
        try:
            item = self._acquire()
            item[1].execute(sql, tuple(params))
            return True
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("database_update", f"{exc} | sql={' '.join(sql.split())[:150]}")
            return False
        finally:
            if item is not None:
                self._release(item)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an IMMEDIATE transaction.

        The transaction is committed on success and rolled back on any exception.
        """
        item = self._acquire()
        conn = item[1]
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        finally:
            self._release(item)

    def init_schema(self):
        """Create the PRD tables if they do not exist."""
        item = None
        try:
            item = self._acquire()
            item[1].executescript(SCHEMA_SQL)
            return True
        except (DatabaseError, sqlite3.Error) as exc:
            log_error("database_init", str(exc))
            return False
        finally:
            if item is not None:
                self._release(item)

    def test_connection(self):
        """Open a new direct connection to the current database file and run a probe."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("connection_test", str(exc))
            return False

    def table_columns(self, table):
        """Return column metadata for a table (empty list if it does not exist)."""
        if table not in PRIMARY_TABLES:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")

    def count_rows(self, table):
        """Return the number of rows in a table, or None if it is not accessible."""
        if table not in PRIMARY_TABLES:
            return None
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return int(rows[0]["c"]) if rows else None


def ensure_default_admin():
    """Create the default administrator account when no administrator exists."""
    if db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1"):
        return False
    sid = DEFAULT_ADMIN["student_id"]
    existing = db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
    if existing:
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (sid,),
        )
    else:
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (sid, DEFAULT_ADMIN["name"], encryptor.md5_hash(DEFAULT_ADMIN["password"])),
        )
    if ok:
        print(
            f"Default administrator created: {sid} / {DEFAULT_ADMIN['password']} "
            "(please change this password after first use)."
        )
        log_system_event("default_admin", f"created default administrator {sid}")
    return ok


def report_database_status():
    """Print the connection status and the structure of the primary tables."""
    print("-" * 60)
    print("Database connection check")
    connected = db_manager.test_connection()
    print(f"  Database file : {db_manager.db_path}")
    print(f"  Connection    : {'OK' if connected else 'FAILED'}")
    if not connected:
        print("-" * 60)
        return False
    all_ok = True
    for table in PRIMARY_TABLES:
        columns = db_manager.table_columns(table)
        count = db_manager.count_rows(table)
        if not columns or count is None:
            print(f"  Table '{table}': NOT ACCESSIBLE")
            all_ok = False
            continue
        print(f"  Table '{table}' ({count} rows):")
        for col in columns:
            pk = " PRIMARY KEY" if col["pk"] else ""
            print(f"      - {col['name']} {col['type']}{pk}")
    print("-" * 60)
    return all_ok


def init_database(verbose=True):
    """Create the schema and default administrator. Returns True when the schema is ready."""
    schema_ok = db_manager.init_schema()
    if schema_ok:
        ensure_default_admin()
    if verbose:
        report_database_status()
    return schema_ok


db_manager = DatabaseManager()

try:
    init_database(verbose=False)
except Exception as exc:  # the import itself must never crash the program
    log_error("database_init", str(exc))
