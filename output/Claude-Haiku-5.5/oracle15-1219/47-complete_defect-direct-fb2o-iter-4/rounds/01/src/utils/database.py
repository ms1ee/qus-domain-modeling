"""SQLite database access layer: connection pool, parameterized queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    ADMIN_DEFAULT_ID,
    ADMIN_DEFAULT_PASSWORD,
    DATABASE_CONFIG,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class BusinessError(Exception):
    """A business rule was violated. Raised inside a transaction to trigger rollback."""


TABLE_SCHEMAS = {
    "user": """
CREATE TABLE IF NOT EXISTS user (
    StudentId VARCHAR(20) PRIMARY KEY,
    Name VARCHAR(20) NOT NULL,
    Password VARCHAR(32) NOT NULL,
    IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
    tel VARCHAR(30),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)""",
    "book": """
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
)""",
    "user_book": """
CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId CHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
    BookId CHAR(30) NOT NULL REFERENCES book (BookId) ON DELETE CASCADE ON UPDATE CASCADE,
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
    BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)""",
}

INDEX_SCHEMAS = [
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
]


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or DATABASE_CONFIG["sqlite_path"]
        self.pool_size = pool_size or DATABASE_CONFIG["pool_size"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._pool_path = self.db_path

    # ----- connection pool -------------------------------------------------
    @staticmethod
    def _open(path):
        try:
            directory = os.path.dirname(os.path.abspath(path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(
                path, timeout=10, check_same_thread=False, isolation_level=None
            )
        except (OSError, sqlite3.Error) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError("Cannot open the database. Check the file path and permissions.") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
        while True:
            try:
                _, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            conn.close()

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
            path = self.db_path
        while True:
            try:
                pooled_path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            if pooled_path == path:
                return path, conn
            conn.close()
        return path, self._open(path)

    def _release(self, path, conn):
        with self._lock:
            current = self.db_path
        if path == current:
            try:
                self._pool.put_nowait((path, conn))
                return
            except queue.Full:
                pass
        conn.close()

    @contextlib.contextmanager
    def _connection(self):
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    # ----- public API -------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("A database query failed. Please try again.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns the affected row count."""
        try:
            with self._connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError("A database update failed. Please try again.") from exc

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Yields a connection; commits on success, rolls back on any exception."""
        try:
            with self._connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    raise DatabaseError("Could not lock the database. Please try again.") from exc
                try:
                    yield conn
                except BaseException:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    raise
                else:
                    conn.execute("COMMIT")
        except sqlite3.Error as exc:
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError("The operation failed and was rolled back. Please try again.") from exc

    @staticmethod
    def fetch_all(conn, sql, params=()):
        """Helper for use inside transaction(): returns a list of dicts."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def fetch_one(conn, sql, params=()):
        """Helper for use inside transaction(): returns a dict or None."""
        rows = DatabaseManager.fetch_all(conn, sql, params)
        return rows[0] if rows else None

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def switch_db_path(self, path):
        with self._lock:
            self.db_path = path

    def close_all(self):
        """Close every pooled connection (used at shutdown and before restores)."""
        with self._lock:
            self._drain_pool()


def init_database(verbose=True):
    """Create the PRD tables if missing, verify access and print the table structure."""
    ensure_directories()

    def say(message):
        if verbose:
            print(message)

    say(f"Database mode: SQLite ({db_manager.db_path})")
    if not db_manager.test_connection():
        say("ERROR: Cannot connect to the database. Check the file path and permissions.")
        return False
    say("Database connection: OK")
    try:
        for ddl in TABLE_SCHEMAS.values():
            db_manager.execute_update(ddl)
        for ddl in INDEX_SCHEMAS:
            db_manager.execute_update(ddl)
        for table in TABLE_SCHEMAS:
            db_manager.execute_query(f"SELECT COUNT(*) AS value FROM {table}")
            say(f"Table '{table}': accessible")
            for column in db_manager.execute_query(f"PRAGMA table_info({table})"):
                flag = " PRIMARY KEY" if column["pk"] else ""
                say(f"    {column['name']:<14} {column['type']:<14}{flag}")
        inserted = db_manager.execute_update(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
            "VALUES (?, ?, ?, 1, NULL)",
            (ADMIN_DEFAULT_ID, "Administrator", encryptor.md5_hash(ADMIN_DEFAULT_PASSWORD)),
        )
        if inserted:
            say(f"Default administrator account created (ID: '{ADMIN_DEFAULT_ID}'). "
                "Change its password after the first login.")
    except DatabaseError as exc:
        say(f"ERROR: database initialization failed: {exc}")
        return False
    log_system_event("DB_INIT", f"database ready at {db_manager.db_path}")
    return True


db_manager = DatabaseManager()
init_database(verbose=True)
