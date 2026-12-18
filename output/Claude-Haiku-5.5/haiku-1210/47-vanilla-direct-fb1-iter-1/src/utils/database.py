"""SQLite database access with connection pooling, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)


class DatabaseError(Exception):
    """Raised when a database operation fails. Messages are safe to show users."""


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)

    def _connect(self):
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            isolation_level=None,  # autocommit; transactions are explicit
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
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

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self._acquire()
            rows = conn.execute(sql, tuple(params)).fetchall()
            result = [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                conn.close()
                conn = None
            log_error("DATABASE_QUERY", f"{exc} | SQL: {sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            if conn is not None:
                self._release(conn)
        return result

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE (auto-committed) and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            rowcount = conn.execute(sql, tuple(params)).rowcount
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                conn.close()
                conn = None
            log_error("DATABASE_UPDATE", f"{exc} | SQL: {sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            if conn is not None:
                self._release(conn)
        return rowcount

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive transaction.

        Commits on normal exit (including an early return) and rolls back on any exception.
        """
        conn = None
        try:
            conn = self._acquire()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except (sqlite3.Error, OSError) as exc:
            if conn is not None:
                conn.close()
                conn = None
            log_error("DATABASE_TRANSACTION", str(exc))
            raise DatabaseError(f"Database transaction failed: {exc}") from exc
        finally:
            if conn is not None:
                self._release(conn)

    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        conn = None
        try:
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("TEST_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        info = {}
        for name in TABLE_NAMES:
            info[name] = self.execute_query(f"PRAGMA table_info({name})")
        return info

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


db_manager = DatabaseManager()
_init_lock = threading.Lock()


def init_database():
    """Create the PRD tables if missing and seed a default administrator. Returns True on success."""
    with _init_lock:
        try:
            for statement in SCHEMA_STATEMENTS:
                db_manager.execute_update(statement)
            admins = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
            if admins[0]["total"] == 0:
                inserted = db_manager.execute_update(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                if inserted:
                    print(
                        f"Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                        f"password '{DEFAULT_ADMIN_PASSWORD}'. Change it after logging in."
                    )
            log_system_event("DATABASE_INIT", f"Schema verified at {db_manager.db_path}")
            return True
        except DatabaseError as exc:
            print(f"Database initialization failed: {exc}")
            return False


# Creating the tables on import, as required by the deployment instructions.
init_database()
