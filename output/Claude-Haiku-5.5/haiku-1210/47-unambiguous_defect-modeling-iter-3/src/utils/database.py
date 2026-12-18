"""SQLite database access: connection pool, transactions, schema creation and checks."""
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_FILE, ensure_directories
from utils.logger import log_error, log_system_event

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
        StudentId CHAR(10) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )""",
)
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite access with a small pool of reusable connections."""

    def __init__(self, db_path: str, max_pool_size: int = 5) -> None:
        self.db_path = db_path
        self.max_pool_size = max_pool_size
        self._idle = []
        self._pool_path = db_path
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10, isolation_level=None,
                               check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self) -> sqlite3.Connection:
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._close_idle_locked()
                self._pool_path = self.db_path
            if self._idle:
                return self._idle.pop()
        return self._connect()

    def _release(self, conn, broken: bool = False) -> None:
        if broken:
            self._safe_close(conn)
            return
        with self._pool_lock:
            if self._pool_path == self.db_path and len(self._idle) < self.max_pool_size:
                self._idle.append(conn)
                return
        self._safe_close(conn)

    @staticmethod
    def _safe_close(conn) -> None:
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_idle_locked(self) -> None:
        for conn in self._idle:
            self._safe_close(conn)
        self._idle.clear()

    def close_all(self) -> None:
        """Close every pooled connection (used at shutdown and before restores)."""
        with self._pool_lock:
            self._close_idle_locked()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return rows as dicts ([] on error)."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | sql={sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def execute_update(self, sql, params=()) -> int:
        """Run a single write statement in autocommit mode; returns the affected row count."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("database update", f"{exc} | sql={sql}")
                return 0
            finally:
                if conn is not None:
                    self._release(conn)

    @contextmanager
    def transaction(self):
        """Atomic transaction: commits on normal exit, rolls back on any exception."""
        with self._write_lock:
            conn = self._acquire()
            broken = False
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        broken = True
                    raise
            finally:
                self._release(conn, broken)

    @staticmethod
    def fetch_all(conn, sql, params=()):
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def fetch_one(conn, sql, params=()):
        row = conn.execute(sql, tuple(params)).fetchone()
        return dict(row) if row is not None else None

    @staticmethod
    def run(conn, sql, params=()) -> int:
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self) -> bool:
        """Open a brand-new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection test", f"{self.db_path}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self) -> bool:
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
            return True
        except sqlite3.Error as exc:
            log_error("create tables", str(exc))
            return False

    def table_exists(self, name: str) -> bool:
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
                                  (name,))
        return bool(rows)

    def get_table_structure(self) -> dict:
        """Return {table: [column info dicts]} for every PRD table."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}


db_manager = DatabaseManager(DB_FILE)


def init_database() -> bool:
    """Create the user, book and user_book tables if they are missing."""
    ensure_directories()
    if not db_manager.test_connection():
        return False
    if not db_manager.create_tables():
        return False
    missing = [table for table in TABLE_NAMES if not db_manager.table_exists(table)]
    if missing:
        log_error("database initialization", f"missing tables: {missing}")
        return False
    log_system_event("database initialized", f"path={db_manager.db_path}")
    return True


try:
    init_database()
except Exception as exc:  # importing must never crash the program
    log_error("database initialization", str(exc))
