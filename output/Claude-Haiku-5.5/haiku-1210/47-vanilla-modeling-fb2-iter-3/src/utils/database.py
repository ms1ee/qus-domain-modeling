"""SQLite connection pool, transactions and schema management."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_CONNECT_TIMEOUT, DB_FILE, POOL_SIZE
from utils.logger import log_error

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
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
]


def _open_connection(path: str) -> sqlite3.Connection:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(
        path,
        timeout=DB_CONNECT_TIMEOUT,
        isolation_level=None,  # autocommit; explicit BEGIN/COMMIT used for transactions
        check_same_thread=False,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class _ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, path: str, size: int) -> None:
        self._path = path
        self._size = max(1, size)
        self._idle: queue.Queue = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def acquire(self) -> sqlite3.Connection:
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self._size:
                conn = _open_connection(self._path)
                self._created += 1
                return conn
        try:
            return self._idle.get(timeout=DB_CONNECT_TIMEOUT)
        except queue.Empty as exc:
            raise sqlite3.OperationalError("Timed out waiting for a database connection.") from exc

    def release(self, conn: sqlite3.Connection) -> None:
        self._idle.put(conn)

    def close_all(self) -> None:
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._lock:
                self._created -= 1


class DatabaseManager:
    TABLES = ("user", "book", "user_book")

    def __init__(self, db_path: str, pool_size: int = POOL_SIZE) -> None:
        self._db_path = db_path
        self._pool_size = pool_size
        self._pool: _ConnectionPool | None = None
        self._pool_lock = threading.RLock()

    @property
    def db_path(self) -> str:
        return self._db_path

    @db_path.setter
    def db_path(self, new_path: str) -> None:
        with self._pool_lock:
            if os.path.abspath(new_path) == os.path.abspath(self._db_path):
                return
            self.close_all()
            self._db_path = new_path

    def _get_pool(self) -> _ConnectionPool:
        with self._pool_lock:
            if self._pool is None:
                self._pool = _ConnectionPool(self._db_path, self._pool_size)
            return self._pool

    def close_all(self) -> None:
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
                self._pool = None

    def execute_query(self, sql: str, params=()) -> list[dict]:
        """Run a SELECT statement and return rows as dictionaries."""
        pool = self._get_pool()
        conn = None
        try:
            conn = pool.acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if conn is not None:
                pool.release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run a write statement outside an explicit transaction. Returns affected rows, -1 on error."""
        pool = self._get_pool()
        conn = None
        try:
            conn = pool.acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            return -1
        finally:
            if conn is not None:
                pool.release(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction. Yields a cursor; commits on success, rolls back on any exception."""
        pool = self._get_pool()
        conn = pool.acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            yield cursor
            conn.execute("COMMIT")
        except BaseException:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            pool.release(conn)

    def test_connection(self) -> bool:
        """Open a brand-new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = _open_connection(self._db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def init_schema(self) -> bool:
        try:
            with self.transaction() as cursor:
                for statement in SCHEMA_STATEMENTS:
                    cursor.execute(statement)
            return True
        except sqlite3.Error as exc:
            log_error("init_schema", str(exc))
            return False

    def count_rows(self, table: str) -> int:
        if table not in self.TABLES:
            raise ValueError(f"Unknown table: {table}")
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return int(rows[0]["c"]) if rows else 0

    def table_structure(self) -> dict[str, list[dict]]:
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in self.TABLES}


db_manager = DatabaseManager(DB_FILE)


def init_database() -> bool:
    """Check the connection, create missing tables and print the table structure."""
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection status: FAILED - cannot open the database file.")
        return False
    if not db_manager.init_schema():
        print("Connection status: FAILED - cannot create the database tables.")
        return False
    print("Connection status: OK (SQLite)")
    for table, columns in db_manager.table_structure().items():
        print(f"Table '{table}' ({db_manager.count_rows(table)} rows):")
        for column in columns:
            pk_marker = " PRIMARY KEY" if column.get("pk") else ""
            print(f"   - {column['name']}  {column['type']}{pk_marker}")
    return True


# Create the PRD tables on import (idempotent).
db_manager.init_schema()
