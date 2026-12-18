"""SQLite data access layer with a connection pool, transactions and schema setup."""

import contextlib
import queue
import re
import sqlite3
import threading
from typing import Any, Iterable, List, Optional

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
    NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
    NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
    NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (NumCanBorrow <= NumStorage),
    CHECK (NumBookinged <= NumStorage)
);

CREATE TABLE IF NOT EXISTS user_book (
    StudentId CHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (StudentId, BookId),
    FOREIGN KEY (StudentId) REFERENCES user (StudentId),
    FOREIGN KEY (BookId) REFERENCES book (BookId)
);

CREATE TABLE IF NOT EXISTS borrow_history (
    Id INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId CHAR(20) NOT NULL,
    BookId CHAR(30) NOT NULL,
    Action VARCHAR(16) NOT NULL,
    ActionTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_borrow_history_book ON borrow_history (BookId);
"""


class DatabaseError(Exception):
    """Raised when a database operation fails; the message is user-friendly."""


class TransactionAbort(Exception):
    """Raised inside a transaction to roll back and report a business error."""


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/transaction helpers."""

    def __init__(self, db_path: Optional[str] = None) -> None:
        self._db_path = db_path or FILE_PATHS["database"]
        self._pool: "queue.Queue[sqlite3.Connection]" = queue.Queue(maxsize=DB_POOL_SIZE)
        self._lock = threading.RLock()

    # ----- configuration -----
    @property
    def db_path(self) -> str:
        return self._db_path

    @db_path.setter
    def db_path(self, value: str) -> None:
        with self._lock:
            self._drain_pool()
            self._db_path = value

    def get_lock(self) -> threading.RLock:
        """Return the lock that serializes database access (used by backup/restore)."""
        return self._lock

    # ----- connection pool -----
    def _open_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self) -> sqlite3.Connection:
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn: sqlite3.Connection) -> None:
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._close(conn)

    def _drain_pool(self) -> None:
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close(conn)

    @staticmethod
    def _close(conn: sqlite3.Connection) -> None:
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @staticmethod
    def _rollback(conn: sqlite3.Connection) -> None:
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @staticmethod
    def _friendly(exc: Exception) -> str:
        text = str(exc).lower()
        if "locked" in text or "busy" in text:
            return "The database is busy. Please try again shortly."
        if "unique" in text or "constraint" in text:
            return "The operation violates a data constraint (duplicate or invalid value)."
        if "unable to open" in text:
            return "Cannot open the database file. Check the path and permissions."
        return "A database error occurred. Please check the logs for details."

    # ----- statement helpers (usable inside a transaction) -----
    @staticmethod
    def query_on(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> List[dict]:
        cursor = conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    @staticmethod
    def update_on(conn: sqlite3.Connection, sql: str, params: Iterable[Any] = ()) -> int:
        return conn.execute(sql, tuple(params)).rowcount

    # ----- public API -----
    def execute_query(self, sql: str, params: Iterable[Any] = ()) -> List[dict]:
        """Run a SELECT with '?' placeholders. Returns a list of dicts (empty on error)."""
        with self._lock:
            conn = None
            try:
                conn = self._acquire()
                return self.query_on(conn, sql, params)
            except sqlite3.Error as exc:
                log_error("DB_QUERY", f"{exc} | sql={sql}")
                return []
            finally:
                if conn is not None:
                    self._release(conn)

    def execute_update(self, sql: str, params: Iterable[Any] = ()) -> int:
        """Run an INSERT/UPDATE/DELETE. Returns affected row count; raises DatabaseError on failure."""
        with self._lock:
            conn = None
            try:
                conn = self._acquire()
                return self.update_on(conn, sql, params)
            except sqlite3.Error as exc:
                log_error("DB_UPDATE", f"{exc} | sql={sql}")
                raise DatabaseError(self._friendly(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    def execute_script(self, script: str) -> None:
        """Execute a multi-statement SQL script."""
        with self._lock:
            conn = None
            try:
                conn = self._acquire()
                conn.executescript(script)
            except sqlite3.Error as exc:
                log_error("DB_SCRIPT", str(exc))
                raise DatabaseError(self._friendly(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT. Rolls back on any exception."""
        with self._lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                if conn is not None:
                    self._rollback(conn)
                log_error("DB_TRANSACTION", str(exc))
                raise DatabaseError(self._friendly(exc)) from exc
            finally:
                if conn is not None:
                    self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                self._close(conn)

    def list_tables(self) -> List[str]:
        rows = self.execute_query("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
        return [row["name"] for row in rows]

    def describe_table(self, table_name: str) -> List[dict]:
        """Return column metadata (PRAGMA table_info) for a table."""
        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", table_name):
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")


db_manager = DatabaseManager()


def _seed_default_admin() -> None:
    rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if rows and rows[0]["cnt"] == 0:
        db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (
                DEFAULT_ADMIN["student_id"],
                DEFAULT_ADMIN["name"],
                encryptor.md5_hash(DEFAULT_ADMIN["password"]),
            ),
        )
        log_system_event("ADMIN_SEED", "Default administrator account created")


def init_database(verbose: bool = True) -> bool:
    """Create the PRD tables if missing, seed the default admin and report status."""
    if verbose:
        print(f"Connecting to SQLite database: {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("ERROR: Could not connect to the database. Check the file path and permissions.")
        return False
    try:
        db_manager.execute_script(SCHEMA_SQL)
        _seed_default_admin()
    except DatabaseError as exc:
        if verbose:
            print(f"ERROR: Database initialization failed: {exc}")
        return False
    if verbose:
        print("Database connection OK. Table structure:")
        for table in ("user", "book", "user_book", "borrow_history"):
            print(f"  Table: {table}")
            for column in db_manager.describe_table(table):
                flags = []
                if column.get("pk"):
                    flags.append("PRIMARY KEY")
                if column.get("notnull"):
                    flags.append("NOT NULL")
                print(f"    - {column['name']:<14} {str(column['type']):<14} {' '.join(flags)}")
        print("Default administrator: ID 'admin' (see Help for details).")
    log_system_event("DATABASE_INIT", f"Database initialized at {db_manager.db_path}")
    return True


try:
    init_database(verbose=False)
except Exception as _init_exc:  # Never crash on import
    log_error("DB_INIT", str(_init_exc))
