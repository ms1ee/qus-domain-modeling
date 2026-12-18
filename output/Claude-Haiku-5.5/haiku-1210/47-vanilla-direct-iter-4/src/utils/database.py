"""SQLite database layer: connection pooling, transactions and schema creation."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS loan_history (
        LoanId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_loan_history_book ON loan_history (BookId)",
    "CREATE INDEX IF NOT EXISTS idx_loan_history_student ON loan_history (StudentId)",
)


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None, pool_size=POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["database"]
        self._pool_size = pool_size
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = self.db_path

    def set_db_path(self, path):
        """Switch to another database file, closing pooled connections."""
        with self._lock:
            self.close_all()
            self.db_path = path

    @staticmethod
    def _open_connection(path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _get_connection(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self.close_all()
                self._pool_path = self.db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        try:
            return self._open_connection(self.db_path)
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECTION", f"Cannot open database: {exc}")
            raise DatabaseError(
                "Unable to connect to the database. Check the database file and its permissions."
            ) from exc

    def _release_connection(self, conn):
        with self._lock:
            if self._pool_path == self.db_path and not self._pool.full():
                try:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    self._pool.put_nowait(conn)
                    return
                except (sqlite3.Error, queue.Full):
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection."""
        with self._lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("The database query could not be completed.") from exc
        finally:
            self._release_connection(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count."""
        conn = self._get_connection()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError("The database update could not be completed.") from exc
        finally:
            self._release_connection(conn)

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an IMMEDIATE transaction.

        The transaction is committed on normal exit and rolled back on any exception.
        """
        conn = self._get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            log_error("TRANSACTION", str(exc))
            raise DatabaseError("The operation could not be completed; no changes were saved.") from exc
        finally:
            self._release_connection(conn)

    def test_connection(self):
        """Open a new connection to the current database file. Returns True on success."""
        conn = None
        try:
            conn = self._open_connection(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("CONNECTION_TEST", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return a mapping of table name to its column information rows."""
        result = {}
        for table in ("user", "book", "user_book", "loan_history"):
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result


def fetch_all(conn, sql, params=()):
    """Run a SELECT inside an existing transaction and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def run(conn, sql, params=()):
    """Run a write statement inside an existing transaction. Returns row count."""
    return conn.execute(sql, tuple(params)).rowcount


db_manager = DatabaseManager()


def init_database():
    """Create the schema if missing and ensure a default administrator exists.

    Returns True on success, False otherwise.
    """
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = fetch_all(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
            if admins == 0:
                run(
                    conn,
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DB_INIT", f"Default administrator '{DEFAULT_ADMIN_ID}' created; change its password")
        log_system_event("DB_INIT", f"Database schema ready at {db_manager.db_path}")
        return True
    except DatabaseError as exc:
        log_error("DB_INIT", str(exc))
        return False


try:
    init_database()
except Exception as exc:  # never let an import crash the program
    log_error("DB_INIT", str(exc))
