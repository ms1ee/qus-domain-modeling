"""SQLite access layer: connection pool, parameterized queries, transactions and schema setup."""
import queue
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from config.settings import DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS, ensure_directories
from utils.logger import log_error

DB_ERRORS = (sqlite3.Error, OSError)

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
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
]

TABLE_NAMES = ("user", "book", "user_book")


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return rows as dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return the first row as a dictionary, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query, update and transaction helpers."""

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = str(db_path)
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)

    def _new_connection(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN/COMMIT for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def set_db_path(self, path):
        """Change the database file and drop pooled connections bound to the old file."""
        self.close_all()
        self.db_path = str(path)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of row dictionaries (empty list on error)."""
        conn = None
        try:
            conn = self._acquire()
            return fetch_all(conn, sql, params)
        except DB_ERRORS as exc:
            log_error("execute_query", str(exc))
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns True on success, False on error."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute(sql, tuple(params))
            return True
        except DB_ERRORS as exc:
            log_error("execute_update", str(exc))
            return False
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside a write transaction. Commits on success, rolls back on error."""
        conn = self._acquire()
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
            self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Check the connection, create the user, book and user_book tables, and optionally print their structure."""
    ensure_directories()
    if not db_manager.test_connection():
        if verbose:
            print(f"[Database] Connection FAILED for {db_manager.db_path}. Check the path and permissions.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
    except DB_ERRORS as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[Database] Schema initialization failed: {exc}")
        return False
    if verbose:
        print(f"[Database] Connected to SQLite database: {db_manager.db_path}")
        for table in TABLE_NAMES:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            if not columns:
                print(f"  Table '{table}': MISSING")
                continue
            print(f"  Table '{table}':")
            for column in columns:
                pk = " PRIMARY KEY" if column["pk"] else ""
                print(f"    - {column['name']} {column['type']}{pk}")
    return True


def _bootstrap():
    """Create the PRD tables when this module is imported."""
    try:
        init_database(verbose=False)
    except Exception as exc:  # never crash on import
        log_error("bootstrap", str(exc))


_bootstrap()
