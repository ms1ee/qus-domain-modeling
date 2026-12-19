"""SQLite database access layer: connection pool, transactions and schema management."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
from config.settings import DB_TIMEOUT_SECONDS, POOL_SIZE
from utils.logger import log_error, log_system_event

TABLE_SCHEMAS = {
    "user": """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)""",
    "book": """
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
)""",
    "user_book": """
CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
)""",
}


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return the first row as a dict, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return all rows as dicts."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, pool_size=POOL_SIZE):
        self.db_path = db_mode_manager.db_path
        self._pool = queue.Queue(maxsize=max(1, pool_size))
        self._write_lock = threading.RLock()
        self._pool_lock = threading.Lock()

    @staticmethod
    def _open_connection(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        """Return (path, connection) from the pool or open a new connection."""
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
        """Return a connection to the pool or close it."""
        if path == self.db_path:
            try:
                self._pool.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        self._close_quietly(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)

    def set_db_path(self, path):
        """Switch to another database file and drop pooled connections."""
        with self._pool_lock:
            self.db_path = path
            self.close_all()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement with '?' placeholders. Returns a list of dicts (empty on error)."""
        try:
            path, conn = self._acquire()
        except (sqlite3.Error, OSError) as exc:
            log_error("database_connect", str(exc))
            return []
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count (0 on error)."""
        with self._write_lock:
            try:
                path, conn = self._acquire()
            except (sqlite3.Error, OSError) as exc:
                log_error("database_connect", str(exc))
                return 0
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount if cursor.rowcount and cursor.rowcount > 0 else 0
            except sqlite3.Error as exc:
                log_error("execute_update", f"{exc} | SQL: {sql}")
                return 0
            finally:
                self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive write transaction.

        The transaction is committed when the block finishes and rolled back when an
        exception escapes the block. Database exceptions are re-raised to the caller.
        """
        with self._write_lock:
            path, conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def table_exists(self, table):
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,))
        return len(rows) > 0

    def get_table_info(self, table):
        """Return the column description of a known table (empty list for unknown tables)."""
        if table not in TABLE_SCHEMAS:
            return []
        return self.execute_query(f"PRAGMA table_info({table})")

    def count_rows(self, table):
        if table not in TABLE_SCHEMAS:
            return 0
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return int(rows[0]["c"]) if rows else 0


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the user, book and user_book tables if they are missing. Returns True on success."""
    try:
        with db_manager.transaction() as conn:
            for name in ("user", "book", "user_book"):
                conn.execute(TABLE_SCHEMAS[name])
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False
    ok = all(db_manager.table_exists(table) for table in TABLE_SCHEMAS)
    log_system_event("database_init", f"tables_ready={ok} path={db_manager.db_path}")
    if verbose:
        print("Database tables are ready." if ok else "Database tables are missing.")
    return ok


def report_database_status():
    """Print the connection status and the structure of every PRD table."""
    connected = db_manager.test_connection()
    print(f"Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    print(f"Connection    : {'OK' if connected else 'FAILED'}")
    for table in TABLE_SCHEMAS:
        info = db_manager.get_table_info(table)
        if not info:
            print(f"Table '{table}': MISSING or not accessible")
            continue
        print(f"Table '{table}' ({db_manager.count_rows(table)} rows):")
        for column in info:
            pk = " PRIMARY KEY" if column.get("pk") else ""
            print(f"    {column['name']:<14} {str(column.get('type') or ''):<12}{pk}")


init_database(verbose=False)
