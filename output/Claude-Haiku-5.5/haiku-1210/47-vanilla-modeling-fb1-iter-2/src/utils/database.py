"""SQLite access layer: connection pool, transactions and schema initialisation."""

import atexit
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


SCHEMA_STATEMENTS = (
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
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book (StudentId)",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterised query helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE, acquire_timeout=10):
        self.db_path = db_path or FILE_PATHS["database_file"]
        self.pool_size = max(1, int(pool_size))
        self.acquire_timeout = acquire_timeout
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0
        self._guard = threading.Lock()

    def _connect(self):
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._guard:
            if self._created < self.pool_size:
                try:
                    conn = self._connect()
                except (sqlite3.Error, OSError) as exc:
                    raise DatabaseError(f"Cannot connect to database: {exc}") from exc
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=self.acquire_timeout)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a database connection.") from exc

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            finally:
                with self._guard:
                    self._created -= 1

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as dictionaries. Returns [] on failure."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("query", f"{exc}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement. Returns affected row count.

        Raises DatabaseError on failure.
        """
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, DatabaseError) as exc:
            log_error("update", f"{exc}")
            raise DatabaseError(str(exc)) from exc
        finally:
            if conn is not None:
                self._release(conn)

    @contextmanager
    def transaction(self):
        """Open a write transaction (BEGIN IMMEDIATE). Commits on success, rolls back on error."""
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", f"{exc}")
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            except BaseException:
                self._rollback(conn)
                raise
        except sqlite3.Error as exc:
            log_error("transaction", f"{exc}")
            raise DatabaseError(f"Transaction could not start: {exc}") from exc
        finally:
            self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", f"connection test failed: {exc}")
            return False

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure

    def close_all(self) -> None:
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._guard:
            self._created = 0


def init_database() -> bool:
    """Create the user, book and user_book tables if they do not exist."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
    except DatabaseError as exc:
        print(f"Database initialisation failed: {exc}")
        return False
    log_system_event("DATABASE_INIT", f"schema ready at {db_manager.db_path}")
    return True


db_manager = DatabaseManager()
atexit.register(db_manager.close_all)
init_database()
