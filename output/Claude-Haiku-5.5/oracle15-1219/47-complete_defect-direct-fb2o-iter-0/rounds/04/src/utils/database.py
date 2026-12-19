"""SQLite database access layer with connection pooling, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS, ensure_directories
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
]

TABLE_NAMES = ("user", "book", "user_book")


class Transaction:
    """Wrapper used inside db_manager.transaction(); exceptions propagate for rollback."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        return [dict(row) for row in self._conn.execute(sql, tuple(params)).fetchall()]

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    def set_db_path(self, db_path):
        self.close_all()
        self.db_path = db_path

    def _connect(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            print("A database error occurred while reading data. Please try again.")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a write statement in autocommit mode. Returns True on success."""
        conn = None
        try:
            with self._write_lock:
                conn = self._acquire()
                conn.execute(sql, tuple(params))
            return True
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            print("A database error occurred while saving data. Please try again.")
            return False
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Atomic block: commits on normal exit, rolls back on any exception."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
            except BaseException:
                if conn is not None:
                    self._release(conn)
                raise
            try:
                yield Transaction(conn)
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    conn.close()
                    conn = None
                raise
            finally:
                if conn is not None:
                    self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False

    def create_tables(self):
        ok = True
        for statement in SCHEMA_STATEMENTS:
            ok = self.execute_update(statement) and ok
        return ok

    def close_all(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


def describe_tables():
    """Return {table_name: [column info dicts]} for the PRD tables."""
    result = {}
    for table in TABLE_NAMES:
        result[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
    return result


def init_database():
    """Check the connection, make sure the PRD tables exist and print their structure."""
    ensure_directories()
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection FAILED. Check the database path and permissions.")
        return False
    print("Database connection OK.")
    if not db_manager.create_tables():
        print("Warning: some tables could not be created.")
        return False
    for table, columns in describe_tables().items():
        print(f"Table '{table}':")
        for col in columns:
            suffix = " (PK)" if col["pk"] else ""
            print(f"  - {col['name']} {col['type']}{suffix}")
    log_system_event("DB_INIT", "database initialised")
    return True


def _bootstrap():
    """Create the PRD tables when this module is imported, if they are missing."""
    try:
        os.makedirs(os.path.dirname(os.path.abspath(db_manager.db_path)), exist_ok=True)
    except OSError:
        pass
    if db_manager.test_connection():
        db_manager.create_tables()


db_manager = DatabaseManager()
_bootstrap()
