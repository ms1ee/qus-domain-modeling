"""SQLite database access: connection pool, transactions and schema management."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import FILE_PATHS, MAX_POOL_SIZE, ensure_directories
from utils.logger import log_error, log_system_event

TABLE_DEFINITIONS = {
    "user": """
        CREATE TABLE IF NOT EXISTS user (
            StudentId TEXT PRIMARY KEY,
            Name TEXT NOT NULL,
            Password TEXT NOT NULL,
            IsAdmin INTEGER DEFAULT 0,
            tel TEXT,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "book": """
        CREATE TABLE IF NOT EXISTS book (
            BookName TEXT NOT NULL,
            BookId TEXT PRIMARY KEY,
            Auth TEXT NOT NULL,
            Category TEXT,
            Publisher TEXT,
            PublishTime DATE,
            NumStorage INTEGER DEFAULT 0,
            NumCanBorrow INTEGER DEFAULT 0,
            NumBookinged INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    "user_book": """
        CREATE TABLE IF NOT EXISTS user_book (
            StudentId TEXT NOT NULL,
            BookId TEXT NOT NULL,
            BorrowTime DATE NOT NULL,
            ReturnTime DATE,
            BorrowState INTEGER DEFAULT 0,
            BookingState INTEGER DEFAULT 0,
            CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (StudentId, BookId),
            FOREIGN KEY (StudentId) REFERENCES user(StudentId) ON DELETE CASCADE,
            FOREIGN KEY (BookId) REFERENCES book(BookId) ON DELETE CASCADE
        )""",
}

INDEX_DEFINITIONS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
]


class DatabaseManager:
    """Thread-safe SQLite access with a simple connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_path"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=MAX_POOL_SIZE)
        self._pool_path = self.db_path

    def _open_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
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
                self._drain_pool()
                self._pool_path = self.db_path
            path = self._pool_path
            try:
                return self._pool.get_nowait(), path
            except queue.Empty:
                pass
        return self._open_connection(), path

    def _release(self, conn, path):
        if conn is None:
            return
        with self._lock:
            if path == self._pool_path:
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
        """Close every pooled connection."""
        with self._lock:
            self._drain_pool()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows (column name -> value)."""
        conn = path = None
        try:
            conn, path = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except Exception as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(conn, path)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns True on success, False otherwise."""
        conn = path = None
        try:
            conn, path = self._acquire()
            conn.execute(sql, tuple(params))
            conn.commit()
            return True
        except Exception as exc:
            if conn is not None and conn.in_transaction:
                conn.rollback()
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            return False
        finally:
            self._release(conn, path)

    @contextmanager
    def transaction(self):
        """Context manager running a write transaction (BEGIN IMMEDIATE takes the write lock)."""
        conn, path = self._acquire()
        try:
            if conn.in_transaction:
                conn.rollback()
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise
        finally:
            self._release(conn, path)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def fetch_all(conn, sql, params=()):
    """Helper for use inside a transaction: return all rows as dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Helper for use inside a transaction: return the first row as dict, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def get_table_structure():
    """Return {table_name: [column info dicts]} for the PRD tables."""
    structure = {}
    for table in TABLE_DEFINITIONS:
        structure[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
    return structure


def init_database(verbose=False):
    """Create the user, book and user_book tables if missing and verify they are accessible."""
    try:
        ensure_directories()
        with db_manager.transaction() as conn:
            for ddl in TABLE_DEFINITIONS.values():
                conn.execute(ddl)
            for ddl in INDEX_DEFINITIONS:
                conn.execute(ddl)
        for table in TABLE_DEFINITIONS:
            rows = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
            if not rows:
                raise RuntimeError(f"Table '{table}' is not accessible")
        log_system_event("DB_INIT", f"Database initialised at {db_manager.db_path}")
        if verbose:
            print(f"Database initialised: {db_manager.db_path}")
        return True
    except Exception as exc:
        log_error("DB_INIT", str(exc))
        if verbose:
            print(f"Database initialisation failed: {exc}")
        return False


# Create the PRD tables when this module is imported.
init_database()
