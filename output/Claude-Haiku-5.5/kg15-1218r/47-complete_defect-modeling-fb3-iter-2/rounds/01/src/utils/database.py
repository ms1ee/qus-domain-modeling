"""SQLite database access: connection pooling, transactions, schema setup and helpers."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        BookId VARCHAR(30) PRIMARY KEY,
        Auth VARCHAR(20) NOT NULL,
        Category VARCHAR(10),
        Publisher VARCHAR(30),
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId VARCHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
]


class TransactionAborted(Exception):
    """Raised inside a transaction block to roll back and report a business failure."""


class DatabaseManager:
    """Thread-safe SQLite access with a simple connection pool."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.Lock()

    def _create_connection(self):
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._create_connection()

    def _release(self, conn):
        if conn is None:
            return
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def reset_pool(self):
        """Close all pooled connections (used after the database file is replaced)."""
        with self._lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows. Returns [] on failure."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE. Returns the affected row count, or -1 on failure."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            return -1
        finally:
            self._release(conn)

    def execute_script(self, statements):
        """Execute a list of DDL statements. Returns True on success."""
        conn = None
        try:
            conn = self._acquire()
            for statement in statements:
                conn.execute(statement)
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_SCHEMA", str(exc))
            return False
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on any exception."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            rows = self.execute_query(f"PRAGMA table_info({table})")
            result[table] = [
                {"name": row["name"], "type": row["type"], "notnull": row["notnull"], "pk": row["pk"]}
                for row in rows
            ]
        return result


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def fetch_one(conn, sql, params=()):
    """Fetch one row inside an open transaction connection as a dict (or None)."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    """Fetch all rows inside an open transaction connection as dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def count_of(sql, params=()):
    """Run a COUNT query and return the integer result (0 on failure)."""
    rows = db_manager.execute_query(sql, params)
    if not rows:
        return 0
    return int(next(iter(rows[0].values())))


def init_database(verbose=False):
    """Create the user, book and user_book tables if they are missing."""
    ok = db_manager.execute_script(SCHEMA_STATEMENTS)
    log_system_event("DB_INIT", "schema verified" if ok else "schema initialisation failed")
    if verbose:
        print(f"Database file: {db_manager.db_path}")
        print(f"Schema status: {'OK' if ok else 'FAILED (see logs/system.log)'}")
        for table, columns in db_manager.describe_tables().items():
            print(f"  Table '{table}':")
            for column in columns:
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"    - {column['name']} {column['type']}{pk}")
    return ok


# Create the PRD tables when this module is imported.
init_database()
