"""SQLite access layer: connection pooling, transactions and schema initialisation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INT DEFAULT 0,
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS book (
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
);
CREATE TABLE IF NOT EXISTS user_book (
    StudentId VARCHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INT DEFAULT 0,
    BookingState INT DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user(StudentId),
    FOREIGN KEY (BookId) REFERENCES book(BookId)
);
"""


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return rows as dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return the first row as a dictionary or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    """Thread-safe SQLite connection pool with explicit transaction support."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self._db_path = db_path
        self._pool_size = max(1, int(pool_size))
        self._idle = queue.Queue(maxsize=self._pool_size)
        self._lock = threading.RLock()

    @property
    def db_path(self) -> str:
        return self._db_path

    @db_path.setter
    def db_path(self, value: str) -> None:
        with self._lock:
            self.close_all()
            self._db_path = value

    def _open_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self._db_path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
            self._idle.put_nowait(conn)
        except queue.Full:
            conn.close()
        except sqlite3.Error:
            conn.close()

    @contextlib.contextmanager
    def _connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    def close_all(self) -> None:
        """Close every pooled connection."""
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT statement. Returns a list of dicts ([] on failure)."""
        try:
            with self._connection() as conn:
                return fetch_all(conn, sql, params)
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()) -> int:
        """Run a write statement in autocommit mode. Returns the affected row count.

        Raises sqlite3.Error after logging when the statement fails.
        """
        try:
            with self._connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("database_update", f"{exc} | sql={sql}")
            raise

    def execute_script(self, script: str) -> None:
        """Execute a multi-statement SQL script."""
        with self._connection() as conn:
            conn.executescript(script)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager that wraps its body in BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
        with self._connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False

    def check_tables(self, names=TABLE_NAMES) -> dict:
        """Return a mapping of table name to whether it exists."""
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table'")
        existing = {row["name"] for row in rows}
        return {name: name in existing for name in names}

    def describe_tables(self) -> dict:
        """Return the column definitions for each PRD table."""
        return {name: self.execute_query(f"PRAGMA table_info({name})") for name in TABLE_NAMES}


def init_database() -> bool:
    """Create the PRD tables (user, book, user_book) if they are missing."""
    ensure_directories()
    try:
        db_manager.execute_script(SCHEMA_SQL)
    except (sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        return False
    status = db_manager.check_tables()
    ok = all(status.values())
    if ok:
        log_system_event("init_database", "all tables are ready")
    else:
        missing = [name for name, present in status.items() if not present]
        log_error("init_database", f"missing tables: {', '.join(missing)}")
    return ok


db_manager = DatabaseManager(FILE_PATHS["db_file"])
init_database()
