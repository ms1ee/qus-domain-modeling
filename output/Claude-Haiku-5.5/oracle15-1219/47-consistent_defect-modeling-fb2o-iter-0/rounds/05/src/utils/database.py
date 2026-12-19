"""SQLite access layer: connection pooling, transactions and schema creation."""

import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails."""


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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BookingState)",
)


def _rows_to_dicts(cursor):
    if cursor.description is None:
        return []
    columns = [column[0] for column in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _rollback_quietly(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class Transaction:
    """Operations executed on the same connection inside one transaction."""

    def __init__(self, connection):
        self._conn = connection

    def query(self, sql, params=()):
        return _rows_to_dicts(self._conn.execute(sql, tuple(params)))

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount

    def renumber_queue(self, book_id):
        """Reassign reservation queue positions 1..n and refresh NumBookinged."""
        rows = self.query(
            "SELECT RecordId FROM user_book WHERE BookId = ? AND BookingState > 0 "
            "ORDER BY BookingState, RecordId",
            (book_id,),
        )
        for position, row in enumerate(rows, start=1):
            self.update("UPDATE user_book SET BookingState = ? WHERE RecordId = ?",
                        (position, row["RecordId"]))
        self.update("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool.

    Assigning ``db_path`` (directly or via set_db_path) closes pooled
    connections and makes sure the schema exists in the new database file.
    """

    def __init__(self, db_path):
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._schema_checked_path = None
        self._db_path = db_path

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        self.close_all()
        self._schema_checked_path = None
        self._db_path = value

    def set_db_path(self, db_path):
        self.db_path = db_path

    def _open_connection(self):
        path = self._db_path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        try:
            # Foreign keys are not enforced: borrowing identifies the borrower by the
            # student ID entered, which need not be a registered account.
            conn.execute("PRAGMA foreign_keys = OFF")
            if self._schema_checked_path != path:
                for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
                    conn.execute(statement)
                self._schema_checked_path = path
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open_connection()

    def _release(self, conn):
        _rollback_quietly(conn)
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextmanager
    def _connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    def close_all(self):
        """Close every pooled connection (used on shutdown, restore and path change)."""
        with self._pool_lock:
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
        """Run a SELECT and return rows as dictionaries keyed by column name."""
        try:
            with self._connection() as conn:
                return _rows_to_dicts(conn.execute(sql, tuple(params)))
        except (sqlite3.Error, OSError) as exc:
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def execute_update(self, sql, params=()):
        """Run a write statement inside its own transaction; returns rowcount."""
        with self._write_lock:
            try:
                with self._connection() as conn:
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                        rowcount = conn.execute(sql, tuple(params)).rowcount
                        conn.execute("COMMIT")
                        return rowcount
                    except BaseException:
                        _rollback_quietly(conn)
                        raise
            except (sqlite3.Error, OSError) as exc:
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError(f"Database update failed: {exc}") from exc

    @contextmanager
    def transaction(self):
        """Yield a Transaction; commit on success, roll back on any exception."""
        with self._write_lock:
            try:
                with self._connection() as conn:
                    try:
                        conn.execute("BEGIN IMMEDIATE")
                        yield Transaction(conn)
                        conn.execute("COMMIT")
                    except BaseException:
                        _rollback_quietly(conn)
                        raise
            except (sqlite3.Error, OSError) as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc

    def create_tables(self) -> bool:
        try:
            with self.transaction() as tx:
                for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
                    tx.update(statement)
            return True
        except DatabaseError:
            return False

    def test_connection(self) -> bool:
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self) -> dict:
        """Return column metadata for the PRD tables."""
        info = {}
        for table in TABLE_NAMES:
            try:
                info[table] = self.execute_query(f"PRAGMA table_info({table})")
            except DatabaseError:
                info[table] = []
        return info


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def _ensure_default_admin():
    try:
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
        if rows and rows[0]["c"] == 0:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("default_admin", f"created default administrator '{DEFAULT_ADMIN_ID}'")
    except DatabaseError:
        pass


def init_database() -> bool:
    """Create the user, book and user_book tables if missing."""
    if not db_manager.create_tables():
        log_system_event("database_init", "failed to create tables")
        return False
    _ensure_default_admin()
    log_system_event("database_init", f"tables ready at {db_manager.db_path}")
    return True


try:
    init_database()
except Exception as exc:  # importing must never crash the program
    log_error("database_init", str(exc))
