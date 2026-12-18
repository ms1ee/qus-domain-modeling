"""SQLite access layer: connection pooling, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

REQUIRED_TABLES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class BusinessError(Exception):
    """Raised inside a transaction to roll back and report a rule violation."""


def fetch_rows(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    cur = conn.execute(sql, tuple(params))
    return [dict(row) for row in cur.fetchall()]


def _close_quietly(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _file_key(path):
    """Identity of the database file (device, inode). None if missing.

    An open pooled connection keeps its inode alive, so a replaced or
    recreated database file always yields a different key.
    """
    try:
        st = os.stat(path)
        return (st.st_dev, st.st_ino)
    except OSError:
        return None


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterised query helpers."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue()

    def _open(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        """Return (path, file_key, connection), reusing only connections to the current file."""
        path = self.db_path
        key = _file_key(path)
        while True:
            try:
                item_path, item_key, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if key is not None and item_path == path and item_key == key:
                return path, key, conn
            _close_quietly(conn)
        conn = self._open(path)
        return path, _file_key(path), conn

    def _release(self, path, key, conn):
        if (path == self.db_path and key is not None and key == _file_key(path)
                and self._pool.qsize() < DB_POOL_SIZE):
            self._pool.put((path, key, conn))
        else:
            _close_quietly(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            _close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        path, key, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, key, conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return list[dict]; returns [] on failure."""
        try:
            with self.connection() as conn:
                return fetch_rows(conn, sql, params)
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run a write statement (autocommit). Returns True on success."""
        try:
            with self.connection() as conn:
                conn.execute(sql, tuple(params))
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            return False

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Any exception rolls back and is re-raised."""
        path, key, conn = self._acquire()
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
            self._release(path, key, conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a probe query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            return False
        finally:
            if conn is not None:
                _close_quietly(conn)


db_manager = DatabaseManager(FILE_PATHS["database_file"])


def init_database(quiet=False):
    """Create the PRD tables if missing and report connection status."""
    def report(message):
        if not quiet:
            print(message)

    if not db_manager.test_connection():
        report(f"[DB] Connection to '{db_manager.db_path}' FAILED. Check the path and permissions.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
    except (sqlite3.Error, OSError) as exc:
        log_error("DB_INIT", str(exc))
        report(f"[DB] Schema initialisation failed: {exc}")
        return False

    rows = db_manager.execute_query("SELECT name FROM sqlite_master WHERE type = 'table'")
    names = {row["name"] for row in rows}
    missing = [table for table in REQUIRED_TABLES if table not in names]
    if missing:
        report(f"[DB] Missing tables: {', '.join(missing)}")
        return False

    if not quiet:
        print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
        for table in REQUIRED_TABLES:
            print(f"  Table '{table}':")
            for col in db_manager.execute_query(f"PRAGMA table_info({table})"):
                flag = " (PK)" if col["pk"] else ""
                print(f"    - {col['name']} {col['type']}{flag}")
    log_system_event("DB_INIT", f"Schema verified at {db_manager.db_path}")
    return True


try:
    init_database(quiet=True)
except Exception as exc:  # never crash on import
    log_error("DB_INIT", f"Unexpected initialisation error: {exc}")
