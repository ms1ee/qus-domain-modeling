"""SQLite database access: connection pool, transactions and schema management."""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, SQLITE_DB_PATH, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    # User table: StudentId, Name, Password (MD5), IsAdmin (0/1), tel, timestamps
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    # Book table: 7 information items plus inventory counters
    """CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,
        BookId VARCHAR(30) PRIMARY KEY,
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
    # Circulation table: loans (BorrowState 1) and reservation queue (BookingState > 0)
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL,
        BookId VARCHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )""",
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_state ON user_book (BorrowState, BookingState)",
)


class DatabaseError(Exception):
    """Raised when a connection, query or transaction fails."""


class DatabaseManager:
    """Thread-safe SQLite access with a simple connection pool."""

    def __init__(self, db_path=SQLITE_DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.RLock()

    # ----- connection handling -------------------------------------------------
    def _connect(self):
        try:
            os.makedirs(os.path.dirname(self.db_path) or ".", exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECT", f"cannot open {self.db_path}: {exc}")
            raise DatabaseError("Cannot connect to the database.") from exc
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
        except sqlite3.Error as exc:
            conn.close()
            raise DatabaseError("Cannot configure the database connection.") from exc
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def set_db_path(self, db_path):
        """Point the manager at another database file and reset pooled connections."""
        with self._lock:
            self.close_all()
            self.db_path = db_path

    def close_all(self):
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

    # ----- public API ----------------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT-style query and return rows as a list of dicts."""
        conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("Query failed.") from exc
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an atomic transaction.

        The transaction is committed on normal exit and rolled back on any error.
        """
        with self._lock:
            conn = self._acquire()
            try:
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                self._safe_rollback(conn)
                log_error("TRANSACTION", str(exc))
                raise DatabaseError("Transaction failed.") from exc
            except Exception:
                self._safe_rollback(conn)
                raise
            finally:
                self._release(conn)

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement in its own transaction; returns the row count."""
        with self.transaction() as conn:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount

    def execute_transaction(self, statements) -> bool:
        """Run several (sql, params) statements atomically."""
        with self.transaction() as conn:
            for sql, params in statements:
                conn.execute(sql, tuple(params))
        return True

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = self._connect()
        except DatabaseError:
            return False
        try:
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("CONNECTION", str(exc))
            return False
        finally:
            conn.close()

    def init_schema(self):
        """Create the PRD tables and indexes if they do not exist."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
        log_system_event("SCHEMA", "tables user, book and user_book verified")

    def describe_tables(self) -> dict:
        """Return the column metadata of each PRD table."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}


db_manager = DatabaseManager()


def _bootstrap_schema():
    """Create the PRD tables when this module is first imported."""
    try:
        db_manager.init_schema()
    except DatabaseError as exc:
        log_error("BOOTSTRAP", str(exc))


_bootstrap_schema()


def _print_table_structure(info: dict):
    for table, columns in info.items():
        print(f"  Table '{table}':")
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"      {column['name']:<14} {(column['type'] or ''):<14} {' '.join(flags)}")


def _ensure_default_admin() -> bool:
    """Make sure at least one administrator exists. Returns True when a default one was created."""
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["c"]) == 0:
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL) "
            "ON CONFLICT(StudentId) DO UPDATE SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP",
            ("admin", "Administrator", encryptor.md5_hash("admin123")),
        )
        log_system_event("DEFAULT_ADMIN", "default administrator account created")
        return True
    return False


def init_database(verbose=True) -> bool:
    """Prepare the database: create directories, tables and a default administrator.

    Reports the connection status and table structure. Returns True when ready.
    """
    try:
        ensure_directories()
    except OSError as exc:
        if verbose:
            print(f"[DB] Cannot create output directories: {exc}")
        return False
    try:
        db_manager.init_schema()
        connected = db_manager.test_connection()
        if verbose:
            status = "OK" if connected else "FAILED"
            print(f"[DB] Connection status: {status} ({db_manager.db_path})")
        if not connected:
            return False
        created = _ensure_default_admin()
        if verbose:
            if created:
                print("[DB] Default administrator created: ID 'admin' (please change its password).")
            print("[DB] Table structure:")
            _print_table_structure(db_manager.describe_tables())
        return True
    except DatabaseError as exc:
        if verbose:
            print(f"[DB] Database error: {exc}")
        return False
