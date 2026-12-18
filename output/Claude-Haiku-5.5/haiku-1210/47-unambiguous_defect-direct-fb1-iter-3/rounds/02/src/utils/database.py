"""SQLite database access layer with connection pooling, transactions and locking."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

EXPECTED_TABLES = ("user", "book", "user_book")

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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON UPDATE CASCADE ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON UPDATE CASCADE ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    cur = conn.execute(sql, tuple(params))
    cols = [d[0] for d in cur.description] if cur.description else []
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _safe_rollback(conn):
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_lock = threading.RLock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _new_connection(self):
        """Open a connection and make sure the PRD tables exist in this database file."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError:
            pass
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _acquire(self):
        with self._pool_lock:
            while True:
                try:
                    path, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                if path == self.db_path:
                    return conn
                conn.close()
        return self._new_connection()

    def _release(self, path, conn, healthy):
        with self._pool_lock:
            if healthy and path == self.db_path and not self._pool.full():
                self._pool.put_nowait((path, conn))
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            while True:
                try:
                    _, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    @contextlib.contextmanager
    def connection(self):
        """Yield a pooled connection and return it to the pool afterwards."""
        path = self.db_path
        conn = self._acquire()
        healthy = True
        try:
            yield conn
        except BaseException:
            healthy = False
            raise
        finally:
            self._release(path, conn, healthy)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically under the global write lock.

        Use the yielded connection for all statements inside the block.
        """
        with self._write_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    _safe_rollback(conn)
                    raise
                else:
                    conn.execute("COMMIT")

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts."""
        try:
            with self.connection() as conn:
                return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | sql={sql.strip()[:120]}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns True on success."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    conn.execute(sql, tuple(params))
                return True
            except sqlite3.Error as exc:
                log_error("database update", f"{exc} | sql={sql.strip()[:120]}")
                return False

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table):
        """Return PRAGMA table_info rows for a table (name, type, notnull, pk ...)."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the PRD tables if missing and report connection status."""
    connected = db_manager.test_connection()
    if verbose:
        print(f"Database engine: SQLite ({db_manager.db_path})")
    if not connected:
        if verbose:
            print("Database connection FAILED. Check the database path and file permissions.")
        return False
    try:
        with db_manager.connection() as conn:
            for stmt in SCHEMA_STATEMENTS:
                conn.execute(stmt)
    except sqlite3.Error as exc:
        log_error("database initialization", str(exc))
        if verbose:
            print("Database initialization FAILED. See logs/system.log for details.")
        return False
    if verbose:
        print("Database connection: OK")
        for table in EXPECTED_TABLES:
            cols = db_manager.get_table_structure(table)
            print(f"Table '{table}': {len(cols)} column(s)")
            for col in cols:
                flags = []
                if col.get("pk"):
                    flags.append("PRIMARY KEY")
                if col.get("notnull"):
                    flags.append("NOT NULL")
                print(f"    {col.get('name')} {col.get('type')} {' '.join(flags)}".rstrip())
    log_system_event("database initialized", db_manager.db_path)
    return True


try:
    init_database(verbose=False)
except Exception as _exc:  # never fail on import
    log_error("database import initialization", repr(_exc))
