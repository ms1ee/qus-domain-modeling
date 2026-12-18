"""SQLite connection pool, transactions, schema creation and inspection."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_TIMEOUT, FILE_PATHS, POOL_SIZE, ensure_directories
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0 AND NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(10) NOT NULL,
        BookId CHAR(6) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
]


def _connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=DB_TIMEOUT, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _safe_rollback(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class _ConnectionPool:
    """A simple bounded pool of SQLite connections."""

    def __init__(self, path: str, size: int) -> None:
        self.path = path
        self.size = size
        self.closed = False
        self._idle: queue.Queue = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                conn = _connect(self.path)
                self._created += 1
                return conn
        try:
            return self._idle.get(timeout=DB_TIMEOUT)
        except queue.Empty as exc:
            raise DatabaseError("All database connections are busy. Please try again.") from exc

    def release(self, conn: sqlite3.Connection) -> None:
        if self.closed:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            return
        self._idle.put(conn)

    def close_all(self) -> None:
        self.closed = True
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


class _Transaction:
    """Operations executed inside an explicit transaction."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def query(self, sql: str, params=()) -> list[dict]:
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def update(self, sql: str, params=()) -> int:
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    """Thread-safe access to the SQLite database through a connection pool."""

    def __init__(self) -> None:
        self.db_path: str = FILE_PATHS["database"]
        self._pool: _ConnectionPool | None = None
        self._lock = threading.RLock()

    def _get_pool(self) -> _ConnectionPool:
        with self._lock:
            if self._pool is None or self._pool.path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                ensure_directories()
                os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
                self._pool = _ConnectionPool(self.db_path, POOL_SIZE)
            return self._pool

    def close_all(self) -> None:
        with self._lock:
            if self._pool is not None:
                self._pool.close_all()
                self._pool = None

    def execute_query(self, sql: str, params=()) -> list[dict]:
        """Run a SELECT and return rows as dictionaries keyed by column name."""
        pool = None
        conn = None
        try:
            pool = self._get_pool()
            conn = pool.acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            if pool is not None and conn is not None:
                pool.release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run INSERT/UPDATE/DELETE in auto-commit mode. Returns affected row count."""
        pool = None
        conn = None
        try:
            pool = self._get_pool()
            conn = pool.acquire()
            return conn.execute(sql, tuple(params)).rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            if pool is not None and conn is not None:
                pool.release(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Commits on success, rolls back on any exception."""
        pool = None
        conn = None
        try:
            pool = self._get_pool()
            conn = pool.acquire()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield _Transaction(conn)
                conn.execute("COMMIT")
            except BaseException:
                _safe_rollback(conn)
                raise
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError(f"Transaction failed: {exc}") from exc
        finally:
            if pool is not None and conn is not None:
                pool.release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False

    def describe_tables(self) -> dict:
        """Return column information for each PRD table."""
        result = {}
        for table in TABLE_NAMES:
            try:
                result[table] = self.execute_query(f"PRAGMA table_info({table})")
            except DatabaseError:
                result[table] = []
        return result

    def count_rows(self, table: str) -> int:
        if table not in TABLE_NAMES:
            raise ValueError("Unknown table name.")
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return int(rows[0]["c"])


db_manager = DatabaseManager()


def init_database() -> bool:
    """Create the user, book and user_book tables if they do not exist."""
    try:
        with db_manager.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
    except (DatabaseError, OSError) as exc:
        log_error("DB_INIT", str(exc))
        return False
    log_system_event("DB_INIT", f"Schema verified at {db_manager.db_path}")
    return True


# Importing this module creates the PRD tables when they are missing.
init_database()
