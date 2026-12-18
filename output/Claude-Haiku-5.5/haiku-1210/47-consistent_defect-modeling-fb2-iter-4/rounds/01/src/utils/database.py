"""SQLite database access: connection pooling, transactions and schema creation."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DATABASE_CONFIG,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. Details are logged, not shown to users."""


class ServiceError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


TABLE_NAMES = ("user", "book", "user_book")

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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)


class DatabaseManager:
    """Pooled SQLite access with serialized write transactions."""

    def __init__(self, db_path, pool_size=5, timeout=10):
        self.db_path = db_path
        self._timeout = timeout
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    def _connect(self, path):
        try:
            conn = sqlite3.connect(
                path, timeout=self._timeout, check_same_thread=False, isolation_level=None
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            log_error("CONNECT", f"cannot open database {path}: {exc}")
            raise DatabaseError("Cannot connect to the database.") from exc

    def _acquire(self):
        """Return (path, connection) taken from the pool or freshly opened."""
        path = self.db_path
        with self._pool_lock:
            while True:
                try:
                    cached_path, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                if cached_path == path:
                    return path, conn
                conn.close()
        return path, self._connect(path)

    def _release(self, path, conn):
        if path != self.db_path:
            conn.close()
            return
        try:
            self._pool.put_nowait((path, conn))
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()) -> list[dict]:
        """Run a SELECT statement and return rows as dictionaries."""
        path, conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("QUERY", f"{exc} | sql={' '.join(sql.split())[:120]}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(path, conn)

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode; return rowcount."""
        path, conn = self._acquire()
        try:
            with self._write_lock:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("UPDATE", f"{exc} | sql={' '.join(sql.split())[:120]}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(path, conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction (commit or rollback)."""
        path, conn = self._acquire()
        self._write_lock.acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException as exc:
            if conn.in_transaction:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
            if isinstance(exc, sqlite3.Error):
                log_error("TRANSACTION", str(exc))
                raise DatabaseError(str(exc)) from exc
            raise
        finally:
            self._release(path, conn)
            self._write_lock.release()

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=self._timeout)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("CONNECTION", f"connection test failed: {exc}")
            return False


ensure_directories()
db_manager = DatabaseManager(
    DATABASE_CONFIG["db_file"],
    pool_size=DATABASE_CONFIG["pool_size"],
    timeout=DATABASE_CONFIG["timeout"],
)


def get_table_info(table_name) -> list[dict]:
    """Return the column structure of a table (empty list on failure)."""
    if table_name not in TABLE_NAMES:
        return []
    try:
        return db_manager.execute_query(f"PRAGMA table_info({table_name})")
    except DatabaseError:
        return []


def init_database(verbose=False) -> bool:
    """Create the PRD tables if missing and seed the default administrator."""
    created_admin = False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            count = conn.execute("SELECT COUNT(*) FROM user").fetchone()[0]
            if count == 0:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                created_admin = True
    except DatabaseError:
        if verbose:
            print("Database connection status: FAILED. Check config/settings.py and file permissions.")
        return False

    if created_admin:
        log_system_event("DB_INIT", "default administrator account created")
    if verbose:
        print(f"Database connection status: OK (SQLite file: {db_manager.db_path})")
        for table in TABLE_NAMES:
            print(f"  Table '{table}' is accessible. Structure:")
            for column in get_table_info(table):
                pk = " PRIMARY KEY" if column["pk"] else ""
                not_null = " NOT NULL" if column["notnull"] else ""
                print(f"    - {column['name']} {column['type'] or 'TEXT'}{pk}{not_null}")
        if created_admin:
            print(
                f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                f"password '{DEFAULT_ADMIN_PASSWORD}'. Please change it after login."
            )
    return True


# Create the PRD tables as soon as the module is imported.
init_database()
