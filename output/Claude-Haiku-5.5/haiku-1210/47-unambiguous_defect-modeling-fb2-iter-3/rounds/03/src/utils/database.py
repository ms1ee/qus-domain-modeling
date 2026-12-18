"""SQLite database access layer with connection pooling and transactions."""
import contextlib
import os
import queue
import sqlite3
import threading
import time

from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class TransactionAbort(Exception):
    """Raised inside a transaction to roll back and report a business-rule failure."""


def fetch_all(conn, sql, params=()):
    """Run a query on an open connection and return a list of dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Run a query on an open connection and return one dict row or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book (BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
)


def _apply_schema(conn):
    """Create tables and seed the default administrator using an open connection."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        row = fetch_one(conn, "SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1")
        if int(row["n"]) == 0:
            password_hash = encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)
            existing = fetch_one(
                conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
            )
            if existing is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", password_hash),
                )
            else:
                conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
            log_system_event("DEFAULT_ADMIN", f"administrator account '{DEFAULT_ADMIN_ID}' ensured")
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/transaction helpers.

    The schema is applied to each database path the first time a connection to it
    is opened. Changing db_path closes idle pooled connections; connections opened
    against a previous path are discarded instead of being reused.
    """

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self._db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._lock = threading.Lock()
        self._open_count = 0
        self._conn_paths = {}
        self._initialized_paths = set()

    # ----- path handling ----------------------------------------------------
    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._lock:
            self._db_path = value
        self.close_all()

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        path = self._db_path
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 5000")
        if path not in self._initialized_paths:
            _apply_schema(conn)
            self._initialized_paths.add(path)
        self._conn_paths[id(conn)] = path
        return conn

    def _open_new(self):
        try:
            return self._connect()
        except (sqlite3.Error, OSError) as exc:
            with self._lock:
                self._open_count -= 1
            log_error("db_connect", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc

    def _is_current(self, conn):
        return self._conn_paths.get(id(conn)) == self._db_path

    def _acquire(self):
        deadline = time.monotonic() + 10
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = None
            if conn is not None:
                if self._is_current(conn):
                    return conn
                self._discard(conn)
                continue
            with self._lock:
                can_open = self._open_count < self.pool_size
                if can_open:
                    self._open_count += 1
            if can_open:
                return self._open_new()
            if time.monotonic() > deadline:
                raise DatabaseError("Timed out waiting for a database connection.")
            try:
                conn = self._pool.get(timeout=0.2)
            except queue.Empty:
                continue
            if self._is_current(conn):
                return conn
            self._discard(conn)

    def _discard(self, conn):
        self._conn_paths.pop(id(conn), None)
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._lock:
            self._open_count = max(0, self._open_count - 1)

    def _release(self, conn, broken=False):
        if conn is None:
            return
        if broken or not self._is_current(conn):
            self._discard(conn)
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._discard(conn)

    def close_all(self):
        """Close all idle pooled connections (used on shutdown, restore and path change)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._discard(conn)

    # ----- public API -------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows. Raises DatabaseError on failure."""
        conn = None
        try:
            conn = self._acquire()
            return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("db_query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a write statement in autocommit mode and return the affected row count."""
        conn = None
        try:
            conn = self._acquire()
            cur = conn.execute(sql, tuple(params))
            return cur.rowcount
        except sqlite3.Error as exc:
            log_error("db_update", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside a BEGIN IMMEDIATE transaction.

        Raising TransactionAbort rolls back and re-raises it; other SQLite errors
        roll back and surface as DatabaseError.
        """
        conn = self._acquire()
        try:
            conn.execute("BEGIN IMMEDIATE")
        except sqlite3.Error as exc:
            self._release(conn, broken=True)
            log_error("db_transaction", f"BEGIN failed: {exc}")
            raise DatabaseError(f"Cannot start transaction: {exc}") from exc
        ok = True
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException as exc:
            ok = self._rollback(conn)
            if isinstance(exc, sqlite3.Error):
                log_error("db_transaction", f"rolled back: {exc}")
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            raise
        finally:
            self._release(conn, broken=not ok)

    def _rollback(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            return True
        except sqlite3.Error as exc:
            log_error("db_rollback", str(exc))
            return False

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self._db_path)), exist_ok=True)
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        result = {}
        for table in TABLES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result

    def create_tables(self):
        """Create the PRD tables if missing and seed the default administrator."""
        conn = None
        broken = False
        try:
            conn = self._acquire()
            _apply_schema(conn)
            self._initialized_paths.add(self._db_path)
        except sqlite3.Error as exc:
            broken = True
            log_error("create_tables", str(exc))
            raise DatabaseError(f"Cannot create tables: {exc}") from exc
        finally:
            self._release(conn, broken=broken)


db_manager = DatabaseManager()


def init_database():
    """Create the database tables if they are missing. Returns True on success."""
    try:
        db_manager.create_tables()
        log_system_event("DATABASE_INIT", f"tables ready at {db_manager.db_path}")
        return True
    except DatabaseError as exc:
        log_error("init_database", str(exc))
        return False


# The interface requires that importing this module creates the PRD tables.
init_database()
