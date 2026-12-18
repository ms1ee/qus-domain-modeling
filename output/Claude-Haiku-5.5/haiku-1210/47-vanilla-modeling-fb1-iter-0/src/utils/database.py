"""SQLite database access: connection pool, transactions and schema management."""
import os
import queue
import sqlite3
import threading
import contextlib

from config.settings import (
    DATABASE_CONFIG,
    DB_FILE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is user-friendly."""


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS system_log (
        LogId INTEGER PRIMARY KEY AUTOINCREMENT,
        OperationTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        OperationType VARCHAR(40) NOT NULL,
        OperationContent TEXT,
        StudentId VARCHAR(20)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_state ON user_book(BorrowState, BookingState)",
]


def fetch_one(conn, sql, params=()):
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_count(conn, sql, params=()) -> int:
    row = fetch_one(conn, sql, params)
    return int(row["c"]) if row else 0


class DatabaseManager:
    TABLES = ("user", "book", "user_book", "system_log")

    def __init__(self, db_path: str = DB_FILE, pool_size: int = DATABASE_CONFIG["pool_size"]):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._created = 0
        self._count_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ------------------------------------------------------------------
    # Connection pool
    # ------------------------------------------------------------------
    def _connect(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        except OSError:
            pass
        conn = sqlite3.connect(self.db_path, timeout=DATABASE_CONFIG["timeout"], check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._count_lock:
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._connect()
            except (sqlite3.Error, OSError) as exc:
                with self._count_lock:
                    self._created -= 1
                log_error("DB_CONNECT", str(exc))
                raise DatabaseError("Cannot connect to the database. Check the database configuration.") from exc
        try:
            return self._pool.get(timeout=30)
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again later.")

    def _release(self, conn) -> None:
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()
            with self._count_lock:
                self._created -= 1

    def _handle_error(self, action: str, sql: str, exc: Exception):
        if isinstance(exc, DatabaseError):
            raise exc
        log_error("DATABASE", f"{action} failed: {exc} | SQL: {sql}")
        raise DatabaseError("A database error occurred. Please try again or contact the administrator.") from exc

    def close_all(self) -> None:
        """Close all pooled connections."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            conn.close()
            with self._count_lock:
                self._created -= 1

    def set_db_path(self, path: str) -> None:
        self.close_all()
        self.db_path = path

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def execute_query(self, sql: str, params=()) -> list:
        """Run a SELECT statement and return rows as a list of dicts."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, DatabaseError) as exc:
            self._handle_error("query", sql, exc)
        finally:
            if conn is not None and conn.in_transaction:
                conn.rollback()
            self._release(conn)

    def execute_update(self, sql: str, params=()) -> int:
        """Run a data-changing statement in its own transaction; return rowcount."""
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except (sqlite3.Error, DatabaseError) as exc:
                if conn is not None and conn.in_transaction:
                    conn.rollback()
                self._handle_error("update", sql, exc)
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside a write transaction.

        Commits on success, rolls back on any exception. Do not nest calls.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                if conn.in_transaction:
                    conn.rollback()
                self._handle_error("transaction", "", exc)
            except BaseException:
                if conn.in_transaction:
                    conn.rollback()
                raise
            finally:
                self._release(conn)

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a probe query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DATABASE_CONFIG["timeout"])
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self) -> None:
        for statement in SCHEMA_STATEMENTS:
            self.execute_update(statement)

    def describe_tables(self) -> dict:
        """Return table name -> list of column descriptions."""
        result = {}
        for table in self.TABLES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result

    def backup_to(self, dest_path: str) -> None:
        """Copy the whole database to dest_path using the SQLite backup API."""
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        with self._write_lock:
            src = sqlite3.connect(self.db_path, timeout=DATABASE_CONFIG["timeout"])
            try:
                dst = sqlite3.connect(dest_path)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()

    def restore_from(self, src_path: str) -> None:
        """Overwrite the current database with a backup file.

        Raises FileNotFoundError, ValueError (not a library backup) or sqlite3.Error.
        """
        if not os.path.isfile(src_path):
            raise FileNotFoundError(src_path)
        with self._write_lock:
            src = sqlite3.connect(src_path)
            try:
                tables = {row[0] for row in src.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                if "user" not in tables or "book" not in tables:
                    raise ValueError("The file is not a valid library backup.")
                dst = sqlite3.connect(self.db_path, timeout=DATABASE_CONFIG["timeout"])
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
        self.create_tables()


db_manager = DatabaseManager()


def _ensure_default_admin() -> None:
    rows = db_manager.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1")
    if not rows:
        db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        log_system_event("INIT", "default administrator account created")
        print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}'. Change its password after first login.")


def init_database() -> bool:
    """Create the PRD tables if missing and ensure an administrator exists."""
    try:
        db_manager.create_tables()
        _ensure_default_admin()
        return True
    except DatabaseError as exc:
        print(f"Database initialization failed: {exc}")
        return False


try:
    init_database()
except Exception as _init_exc:  # never let import crash the program
    log_error("DB_INIT", str(_init_exc))
