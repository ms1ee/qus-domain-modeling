"""SQLite database access: connection pool, transactions and schema initialization.

Note: user_book uses an AUTOINCREMENT RecordId primary key so that one user may hold
up to two concurrent loans of the same book (the PRD's duplicate-borrow rule).
"""
import contextlib
import os
import queue
import sqlite3

from config.settings import DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event

DB_ERRORS = (sqlite3.Error, OSError)
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Thread-safe pool of SQLite connections with transaction helpers."""

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)

    def _create_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._close_quietly(conn)

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def reset_pool(self):
        """Close all pooled connections (used after the database path or file changes)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            if conn.in_transaction:
                conn.rollback()
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside an immediate transaction; commit on success, roll back on error."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except BaseException:
            if conn.in_transaction:
                conn.rollback()
            raise
        finally:
            self._release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name. Returns [] on error."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except DB_ERRORS as exc:
            log_error("query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in a transaction and return the affected row count.

        Raises sqlite3.Error or OSError on failure (after rolling back).
        """
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)


db_manager = DatabaseManager()


def initialize_schema():
    """Create the PRD tables if they do not exist."""
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)


def init_database(verbose=True):
    """Check the connection, create missing tables and report status and table structure.

    Returns True when the database is ready for use.
    """
    if verbose:
        print("[Database] Engine: SQLite")
        print(f"[Database] File  : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Database] Connection FAILED. Check the database file path and permissions.")
        return False
    try:
        initialize_schema()
    except DB_ERRORS as exc:
        log_error("database_init", str(exc))
        print("[Database] Could not create the tables. See logs/system.log for details.")
        return False

    all_ok = True
    if verbose:
        print("[Database] Connection OK")
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        counts = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")
        if not columns or not counts:
            all_ok = False
            print(f"[Database] Table '{table}': NOT accessible")
            continue
        if verbose:
            print(f"[Database] Table '{table}': accessible, {counts[0]['total']} row(s)")
            for column in columns:
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"             - {column['name']} {column['type']}{pk}")
    log_system_event("database_init", f"schema verified; all_tables_ok={all_ok}")
    return all_ok


try:
    initialize_schema()
except DB_ERRORS as _exc:
    log_error("database_init", f"automatic schema creation failed: {_exc}")
