"""SQLite access layer: connection pool, parameterised queries and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading

from config import settings
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. Details are logged; messages shown to users stay generic."""


class TransactionAbort(Exception):
    """Raised inside a transaction block to roll back and report a business rule failure."""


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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book(BookId) ON DELETE CASCADE ON UPDATE CASCADE
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


def _rows_to_dicts(cursor):
    if cursor.description is None:
        return []
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def fetch_all(cursor, sql, params=()):
    """Run a query on an open transaction cursor and return rows as dicts."""
    cursor.execute(sql, tuple(params))
    return _rows_to_dicts(cursor)


def fetch_one(cursor, sql, params=()):
    """Run a query on an open transaction cursor and return the first row or None."""
    rows = fetch_all(cursor, sql, params)
    return rows[0] if rows else None


class DatabaseManager:
    """Manages a small pool of SQLite connections and provides query/transaction helpers."""

    def __init__(self, db_path=None, pool_size=settings.DB_POOL_SIZE):
        self.db_path = db_path or settings.FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.RLock()

    def _connect(self):
        try:
            directory = os.path.dirname(os.path.abspath(self.db_path))
            os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(
                self.db_path,
                timeout=settings.DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("db_connect", f"cannot connect to {self.db_path}: {exc}")
            raise DatabaseError("Cannot connect to the database.") from exc

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @staticmethod
    def _rollback(conn):
        if conn is None:
            return
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def set_db_path(self, path):
        """Switch to another database file, closing pooled connections first."""
        with self._lock:
            self.close_all()
            self.db_path = path

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement with '?' placeholders and return a list of dict rows."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return _rows_to_dicts(cursor)
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("Database query failed.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the number of affected rows."""
        conn = None
        try:
            conn = self._acquire()
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError("Database update failed.") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically with a write lock (BEGIN IMMEDIATE).

        Raise TransactionAbort inside the block to roll back and report a business failure.
        """
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.cursor()
            yield cursor
            conn.execute("COMMIT")
        except TransactionAbort:
            self._rollback(conn)
            raise
        except (sqlite3.Error, OSError) as exc:
            self._rollback(conn)
            log_error("transaction", str(exc))
            raise DatabaseError("Database operation failed.") from exc
        except BaseException:
            self._rollback(conn)
            raise
        finally:
            self._release(conn)

    def test_connection(self):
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


db_manager = DatabaseManager()


def _ensure_default_admin(cursor):
    """Create the bootstrap administrator account when no administrator exists."""
    row = fetch_one(cursor, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if row and int(row["cnt"]) == 0:
        cursor.execute(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (
                settings.DEFAULT_ADMIN_ID,
                "Administrator",
                encryptor.md5_hash(settings.DEFAULT_ADMIN_PASSWORD),
            ),
        )
        log_system_event(
            "default_admin",
            f"default administrator '{settings.DEFAULT_ADMIN_ID}' created; change its password",
        )


def init_database():
    """Create the PRD tables if they are missing. Returns True on success."""
    try:
        with db_manager.transaction() as cursor:
            for statement in SCHEMA_STATEMENTS:
                cursor.execute(statement)
            _ensure_default_admin(cursor)
    except (DatabaseError, TransactionAbort) as exc:
        log_error("init_database", str(exc))
        return False
    log_system_event("init_database", f"schema ready at {db_manager.db_path}")
    return True


def get_table_structure(table_name):
    """Return PRAGMA table_info rows for one of the PRD tables (empty list on failure)."""
    if table_name not in TABLE_NAMES:
        return []
    try:
        return db_manager.execute_query(f"PRAGMA table_info({table_name})")
    except DatabaseError:
        return []


init_database()
