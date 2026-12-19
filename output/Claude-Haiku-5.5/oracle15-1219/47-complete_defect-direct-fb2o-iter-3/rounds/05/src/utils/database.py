"""SQLite access layer: connection pool, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_CONNECT_TIMEOUT, FILE_PATHS, POOL_SIZE
from utils.logger import log_error, log_system_event

SCHEMA_STATEMENTS = (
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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE ON UPDATE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
)

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers."""

    def __init__(self, db_path, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue()
        self._created = 0
        self._lock = threading.Lock()

    def _new_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_CONNECT_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            create = self._created < self.pool_size
            if create:
                self._created += 1
        if create:
            try:
                return self._new_connection()
            except Exception:
                with self._lock:
                    self._created -= 1
                raise
        return self._pool.get(timeout=DB_CONNECT_TIMEOUT)

    def _release(self, conn):
        if conn is not None:
            self._pool.put(conn)

    def set_db_path(self, db_path):
        """Change the database file and close idle pooled connections."""
        with self._lock:
            self.db_path = db_path
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
                self._created -= 1

    def execute_query(self, sql, params=()):
        """Run a SELECT and return rows as dictionaries. Returns [] on error."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except Exception as exc:
            log_error("database_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a single write statement (autocommit). Returns True on success."""
        conn = None
        try:
            conn = self._acquire()
            conn.execute(sql, tuple(params))
            return True
        except Exception as exc:
            log_error("database_update", f"{exc} | SQL: {sql}")
            return False
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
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
        """Open a brand-new connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_CONNECT_TIMEOUT)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except Exception as exc:
            log_error("connection_test", str(exc))
            return False

    def describe_tables(self):
        """Return {table_name: [column info rows]} for the PRD tables."""
        info = {}
        for table in TABLE_NAMES:
            info[table] = self.execute_query(f"PRAGMA table_info({table})")
        return info


def init_database():
    """Create the PRD tables if they do not exist. Returns True on success."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("database_init", f"Schema ready at {db_manager.db_path}")
        return True
    except Exception as exc:
        log_error("database_init", str(exc))
        return False


db_manager = DatabaseManager(FILE_PATHS["db_file"])
init_database()
