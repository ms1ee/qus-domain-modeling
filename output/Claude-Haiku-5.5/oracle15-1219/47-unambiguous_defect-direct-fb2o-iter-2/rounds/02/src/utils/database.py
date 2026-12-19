"""SQLite database access: connection pool, transactions and schema management."""
import queue
import sqlite3
import threading
import contextlib

from config.settings import (
    DB_PATH,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. Messages are kept user-friendly."""


TABLE_NAMES = ("user", "book", "user_book")

# Note: SQLite has no "ON UPDATE CURRENT_TIMESTAMP"; UpdateTime is maintained explicitly in updates.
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
        StudentId VARCHAR(20) NOT NULL,
        BookId VARCHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user(StudentId),
        FOREIGN KEY (BookId) REFERENCES book(BookId)
    )
    """,
]


def conn_fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


def conn_fetch_one(conn, sql, params=()):
    """Run a SELECT on an open connection and return one dict or None."""
    row = conn.execute(sql, params).fetchone()
    return dict(row) if row is not None else None


class DatabaseManager:
    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._write_lock = threading.RLock()

    def _new_connection(self):
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError("Unable to connect to the database.") from exc

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Execute a read query and return the rows as a list of dicts."""
        conn = self._acquire()
        try:
            return conn_fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            log_error("query", f"{exc} | sql={sql}")
            raise DatabaseError("A database query failed.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Execute a write statement in its own transaction and return the affected row count."""
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.execute(sql, params)
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("update", f"{exc} | sql={sql}")
                raise DatabaseError("A database update failed.") from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commit on success, roll back on error.

        Statements inside the block must use the yielded connection, not execute_update.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except Exception as exc:
                try:
                    conn.rollback()
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError("Transaction failed and was rolled back.") from exc
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result

    def close_all(self):
        """Close all pooled connections."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


db_manager = DatabaseManager(DB_PATH, DB_POOL_SIZE)


def init_database():
    """Create the PRD tables if they are missing and seed a default administrator."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = conn_fetch_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if admins["c"] == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("init_database", "default administrator account created")
        log_system_event("init_database", "schema verified")
        return True
    except DatabaseError:
        return False


init_database()
