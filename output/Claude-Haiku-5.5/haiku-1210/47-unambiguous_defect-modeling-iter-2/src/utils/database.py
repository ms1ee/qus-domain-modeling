"""SQLite database access: connection pool, transactions, and schema management."""
import contextlib
import os
import queue
import sqlite3
import threading

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database failure carrying a user-friendly message."""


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
        StudentId CHAR(10) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user FOR EACH ROW
    BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book FOR EACH ROW
    BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END""",
    """CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book FOR EACH ROW
    BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
        WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
    END""",
]


class DatabaseManager:
    """Manages a pool of SQLite connections, parameterized queries, and transactions."""

    def __init__(self, db_path=None, pool_size=None):
        self.db_path = db_path or settings.DB_PATH
        self.pool_size = pool_size or settings.DB_POOL_SIZE
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=settings.DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _ensure_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                self._close_pool_locked()
                self._pool = queue.Queue(maxsize=self.pool_size)
                self._pool_path = self.db_path
            return self._pool, self._pool_path

    def _close_pool_locked(self):
        if self._pool is None:
            return
        while True:
            try:
                self._pool.get_nowait().close()
            except queue.Empty:
                break
            except sqlite3.Error:
                continue

    def _acquire(self):
        pool, path = self._ensure_pool()
        try:
            return path, pool.get_nowait()
        except queue.Empty:
            pass
        try:
            return path, self._connect(path)
        except (OSError, sqlite3.Error) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc

    def _release(self, conn, path):
        with self._pool_lock:
            pool = self._pool
            if pool is not None and path == self._pool_path:
                try:
                    pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        conn.close()

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of the block."""
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, path)

    def reset_pool(self) -> None:
        """Close all pooled connections (used after restores or on shutdown)."""
        with self._pool_lock:
            self._close_pool_locked()
            self._pool = None
            self._pool_path = None

    # ----- error helpers ---------------------------------------------------
    @staticmethod
    def _friendly_message(exc) -> str:
        message = str(exc).lower()
        if "locked" in message or "busy" in message:
            return "The database is busy. Please try again."
        if "unique" in message or "constraint" in message:
            return "The operation conflicts with existing data."
        if "unable to open" in message:
            return "Cannot open the database file."
        return "A database error occurred."

    def _wrap(self, exc, operation, sql=""):
        log_error(operation, f"{exc} | SQL: {sql}" if sql else str(exc))
        return DatabaseError(self._friendly_message(exc))

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT and return rows as a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            raise self._wrap(exc, "query", sql) from exc

    def execute_update(self, sql, params=()) -> int:
        """Run a data-changing statement (auto-committed) and return the affected row count."""
        try:
            with self.connection() as conn:
                return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            raise self._wrap(exc, "update", sql) from exc

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction with an immediate write lock. Commits on normal exit, rolls back on error."""
        with self._write_lock:
            path, conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._safe_rollback(conn)
                    raise
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._safe_rollback(conn)
                raise self._wrap(exc, "transaction") from exc
            finally:
                self._release(conn, path)

    @staticmethod
    def tx_query(conn, sql, params=()) -> list:
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def tx_update(conn, sql, params=()) -> int:
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self) -> bool:
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=settings.DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table: str) -> list:
        """Return PRAGMA table_info rows for a known table name."""
        if table not in ("user", "book", "user_book"):
            raise ValueError("Unknown table name.")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database() -> bool:
    """Create the user, book, and user_book tables if missing and ensure the default administrator exists."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            existing = db_manager.tx_query(conn, "SELECT StudentId FROM user WHERE StudentId = ?",
                                           (settings.DEFAULT_ADMIN_ID,))
            if not existing:
                db_manager.tx_update(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (settings.DEFAULT_ADMIN_ID, settings.DEFAULT_ADMIN_NAME,
                     encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("init_database",
                                 "Default administrator account created; change its password.")
        log_system_event("init_database", "Database schema verified.")
        return True
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        print(f"Warning: database initialization failed: {exc}")
        return False


def report_database_status() -> bool:
    """Print connection status and the structure of each PRD table."""
    print(f"Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection    : FAILED - the database cannot be opened.")
        return False
    print("Connection    : OK")
    healthy = True
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.get_table_structure(table)
            if not columns:
                print(f"Table '{table}': MISSING")
                healthy = False
                continue
            count = db_manager.execute_query(f"SELECT COUNT(*) AS total FROM {table}")[0]["total"]
            print(f"Table '{table}': accessible, {count} row(s)")
            for column in columns:
                suffix = " (PRIMARY KEY)" if column["pk"] else ""
                print(f"    - {column['name']} {column['type']}{suffix}")
        except DatabaseError as exc:
            print(f"Table '{table}': ERROR - {exc}")
            healthy = False
    return healthy


init_database()
