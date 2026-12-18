"""SQLite database access: connection pool, transactions and schema management."""
import queue
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from config.settings import DB_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
        BookId TEXT NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_state ON user_book(StudentId, BorrowState)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails (details are logged, not shown)."""


class BusinessError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


def escape_like(text: str) -> str:
    """Escape LIKE wildcards so user input is matched literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class DatabaseManager:
    """Pooled SQLite connections with transaction support."""

    def __init__(self, db_path=None, pool_size: int = DB_POOL_SIZE):
        self.db_path = str(db_path) if db_path else str(DB_PATH)
        self.pool_size = max(1, int(pool_size))
        self._lock = threading.RLock()
        self._pool = queue.Queue()
        self._created = 0

    # ----- connection management -------------------------------------------
    def _create_connection(self, path):
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                                   check_same_thread=False, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
        except (OSError, sqlite3.Error) as exc:
            log_error("database_connection", f"cannot open {path}: {exc}")
            raise DatabaseError("Cannot connect to the database.") from exc
        return conn

    @staticmethod
    def _close(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _discard(self, conn):
        """Close a connection and free its slot. Caller must hold the lock."""
        self._close(conn)
        self._created -= 1

    def _acquire(self):
        """Return (path, connection) from the pool, creating one if needed."""
        deadline = time.monotonic() + DB_TIMEOUT_SECONDS
        while True:
            with self._lock:
                path = self.db_path
                try:
                    item_path, conn = self._pool.get_nowait()
                except queue.Empty:
                    if self._created < self.pool_size:
                        conn = self._create_connection(path)
                        self._created += 1
                        return path, conn
                else:
                    if item_path == path:
                        return path, conn
                    self._discard(conn)
                    continue
            if time.monotonic() > deadline:
                raise DatabaseError("Timed out waiting for a free database connection.")
            try:
                item_path, conn = self._pool.get(timeout=0.2)
            except queue.Empty:
                continue
            with self._lock:
                if item_path == self.db_path:
                    return item_path, conn
                self._discard(conn)

    def _release(self, path, conn):
        with self._lock:
            if path == self.db_path:
                self._pool.put((path, conn))
            else:
                self._discard(conn)

    def test_connection(self) -> bool:
        """Open a fresh connection to the current db_path and run a trivial query."""
        conn = None
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("database_connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                self._close(conn)

    def close_all(self) -> None:
        """Close every pooled connection."""
        with self._lock:
            while True:
                try:
                    _, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                self._discard(conn)

    # ----- statements -------------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return rows as dictionaries."""
        path, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("database_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database query failed.") from exc
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        path, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("database_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database update failed.") from exc
        finally:
            self._release(path, conn)

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (rollback on error)."""
        path, conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                self._rollback(conn)
                raise
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            self._rollback(conn)
            log_error("database_transaction", str(exc))
            raise DatabaseError("A database transaction failed.") from exc
        finally:
            self._release(path, conn)

    # ----- schema -----------------------------------------------------------
    def create_tables(self) -> bool:
        """Create the user, book and user_book tables if they are missing."""
        try:
            path, conn = self._acquire()
        except DatabaseError as exc:
            log_error("create_tables", str(exc))
            return False
        try:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            log_system_event("DB_INIT", f"schema verified at {path}")
            return True
        except sqlite3.Error as exc:
            log_error("create_tables", str(exc))
            return False
        finally:
            self._release(path, conn)

    def get_table_info(self, table: str) -> list:
        """Return PRAGMA table_info rows for a known table name."""
        if table not in TABLE_NAMES:
            raise DatabaseError("Unknown table.")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def _bootstrap() -> None:
    """Create the PRD tables when this module is imported."""
    try:
        db_manager.create_tables()
    except DatabaseError as exc:
        log_error("bootstrap", str(exc))


_bootstrap()


def init_database(verbose: bool = True) -> bool:
    """Check the connection, create tables if needed and report their structure."""
    if verbose:
        print(f"Connecting to SQLite database: {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("[ERROR] Database connection failed. Check the database path and permissions.")
        return False
    if not db_manager.create_tables():
        if verbose:
            print("[ERROR] Could not create or verify the database tables.")
        return False
    if verbose:
        print("[OK] Database connection established.")
    for table in TABLE_NAMES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")[0]["total"]
            columns = db_manager.get_table_info(table)
        except DatabaseError:
            if verbose:
                print(f"[ERROR] Table '{table}' is not accessible.")
            return False
        if verbose:
            print(f"[OK] Table '{table}' is accessible ({count} record(s)). Structure:")
            for column in columns:
                flags = []
                if column["pk"]:
                    flags.append("PRIMARY KEY")
                if column["notnull"]:
                    flags.append("NOT NULL")
                print(f"      {column['name']:<14} {(column['type'] or 'TEXT'):<12} {' '.join(flags)}")
    return True
