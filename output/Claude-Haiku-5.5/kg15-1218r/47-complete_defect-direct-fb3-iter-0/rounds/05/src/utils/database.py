"""SQLite database layer: connection pool, transactions, and schema creation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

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
        BookId CHAR(30) PRIMARY KEY,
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
]

INDEX_STATEMENTS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]

TABLE_NAMES = ("user", "book", "user_book")


def friendly_db_error(operation, exc):
    """Log a database exception and return a user-friendly message."""
    log_error(operation, f"{type(exc).__name__}: {exc}")
    return "A database error occurred. Please try again later."


class DatabaseManager:
    """Manages pooled SQLite connections and transactions."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue()
        self._pool_size = DB_POOL_SIZE
        self._write_lock = threading.RLock()
        self._local = threading.local()

    @staticmethod
    def _open_connection(path):
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    @staticmethod
    def _close_quietly(conn):
        if conn is None:
            return
        try:
            conn.close()
        except Exception:
            pass

    def _acquire(self):
        """Return (path, connection) from the pool or open a new one."""
        path = self.db_path
        while True:
            try:
                cached_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if cached_path == path:
                return path, conn
            self._close_quietly(conn)
        return path, self._open_connection(path)

    def _release(self, path, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except Exception:
            self._close_quietly(conn)
            return
        if path == self.db_path and self._pool.qsize() < self._pool_size:
            self._pool.put((path, conn))
        else:
            self._close_quietly(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    @contextlib.contextmanager
    def connection(self):
        """Provide a connection (the active transaction connection if one exists)."""
        active = getattr(self._local, "conn", None)
        if active is not None:
            yield active
            return
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically. Nested transactions join the outer one."""
        active = getattr(self._local, "conn", None)
        if active is not None:
            yield active
            return
        with self._write_lock:
            path, conn = self._acquire()
            self._local.conn = conn
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except BaseException:
                conn.rollback()
                raise
            finally:
                self._local.conn = None
                self._release(path, conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        with self.connection() as conn:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in a transaction; returns rowcount."""
        active = getattr(self._local, "conn", None)
        if active is not None:
            return active.execute(sql, tuple(params)).rowcount
        with self.transaction() as conn:
            return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            conn = self._open_connection(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except Exception as exc:
            log_error("test_connection", f"{type(exc).__name__}: {exc}")
            return False
        finally:
            self._close_quietly(conn)


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the PRD tables if missing, verify access and optionally print the structure."""
    try:
        ensure_directories()
    except OSError as exc:
        log_error("init_database", f"cannot create directories: {exc}")
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED for {db_manager.db_path}. Check file permissions.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
                conn.execute(statement)
    except sqlite3.Error as exc:
        if verbose:
            print(f"[DB] {friendly_db_error('init_database', exc)}")
        return False
    if verbose:
        print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
        try:
            for table in TABLE_NAMES:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
                print(f"[DB] Table '{table}' is accessible ({count} record(s)).")
                for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                    pk = " PRIMARY KEY" if column["pk"] else ""
                    print(f"       - {column['name']} {column['type']}{pk}")
        except sqlite3.Error as exc:
            print(f"[DB] {friendly_db_error('init_database', exc)}")
            return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True


try:
    init_database(verbose=False)
except Exception as _init_exc:  # Import must never crash the program.
    log_error("import_database", f"{type(_init_exc).__name__}: {_init_exc}")
