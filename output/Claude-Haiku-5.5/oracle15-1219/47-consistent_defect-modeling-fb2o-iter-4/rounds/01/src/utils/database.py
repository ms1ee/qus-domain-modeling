"""SQLite database access: connection pool, parameterized queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import FILE_PATHS, POOL_SIZE
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Database-level failure; the message is safe to show to users."""


class BusinessError(Exception):
    """Business-rule violation; the message is shown to users."""


SCHEMA_STATEMENTS = [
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId VARCHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
    FOR EACH ROW BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
    FOR EACH ROW BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
    FOR EACH ROW BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP WHERE RecordId = NEW.RecordId;
    END
    """,
]

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite connection pool with parameterized queries and transactions."""

    def __init__(self, db_path=None, pool_size=POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._idle = queue.Queue()
        self._created = 0
        self._guard = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _open(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                                   isolation_level=None)
        except (OSError, sqlite3.Error) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._guard:
            can_create = self._created < self.pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._open()
            except DatabaseError:
                with self._guard:
                    self._created -= 1
                raise
        try:
            return self._idle.get(timeout=15)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _release(self, conn):
        self._idle.put(conn)

    def close_all(self):
        """Close all idle pooled connections (used on shutdown and before restore)."""
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._guard:
                self._created -= 1

    # ----- queries ---------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders. Returns a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        conn = self._acquire()
        try:
            with self._write_lock:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while saving data.") from exc
        finally:
            self._release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error as exc:
            log_error("DB_ROLLBACK", str(exc))

    @contextlib.contextmanager
    def transaction(self):
        """Atomic write transaction. Commits on success, rolls back on any exception.

        Uses BEGIN IMMEDIATE and a process-level write lock to prevent conflicting writes.
        Usage: ``with db_manager.transaction() as conn: conn.execute(...)``.
        """
        conn = self._acquire()
        try:
            with self._write_lock:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    log_error("DB_TRANSACTION", str(exc))
                    raise DatabaseError("The database is busy. Please try again.") from exc
                try:
                    yield conn
                except BaseException as exc:
                    self._rollback(conn)
                    if isinstance(exc, sqlite3.Error):
                        log_error("DB_TRANSACTION", str(exc))
                        raise DatabaseError("The operation failed and was rolled back.") from exc
                    raise
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("DB_COMMIT", str(exc))
                    raise DatabaseError("The operation could not be saved and was rolled back.") from exc
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            log_system_event("DB_CONNECT", f"connection ok: {self.db_path}")
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("DB_CONNECT", str(exc))
            return False


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables (and indexes/triggers) if missing."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("DB_INIT", "schema verified: user, book, user_book")
        return True
    except DatabaseError as exc:
        log_error("DB_INIT", str(exc))
        return False


def get_table_structure(table_name):
    """Return column descriptions (name, type, notnull, pk) for a known table."""
    if table_name not in TABLE_NAMES:
        return []
    return db_manager.execute_query(f"PRAGMA table_info({table_name})")


# Create the PRD tables on import.
_SCHEMA_READY = init_database()
