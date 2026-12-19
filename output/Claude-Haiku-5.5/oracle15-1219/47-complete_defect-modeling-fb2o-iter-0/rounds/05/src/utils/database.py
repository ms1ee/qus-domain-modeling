"""SQLite database access: connection pool, parameterized queries, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_POOL_SIZE, DB_TIMEOUT_SECONDS, FILE_PATHS
from utils.logger import log_error, log_system_event

FRIENDLY_DB_ERROR = "A database error occurred. Please try again. Details were written to the system log."
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised for database failures. The message is safe to show to users."""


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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
)


def _fetch_all(conn, sql, params=()):
    rows = conn.execute(sql, tuple(params)).fetchall()
    return [dict(row) for row in rows]


def query_in(conn, sql, params=()):
    """Run a SELECT on an existing connection (used inside transactions)."""
    return _fetch_all(conn, sql, params)


def update_in(conn, sql, params=()):
    """Run an INSERT/UPDATE/DELETE on an existing connection and return the row count."""
    cursor = conn.execute(sql, tuple(params))
    return cursor.rowcount


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/update/transaction helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.Lock()

    def _connect(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(
                self.db_path,
                timeout=DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("db_connect", str(exc))
            raise DatabaseError("Unable to connect to the database. Check the database file and its permissions.") from exc

    def acquire(self):
        """Take a connection from the pool (or open a new one)."""
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def release(self, conn):
        """Return a connection to the pool, closing it if the pool is full."""
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close every pooled connection (used before restoring a backup and on shutdown)."""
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
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = None
        try:
            conn = self.acquire()
            return _fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            self.release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode and return the row count."""
        conn = None
        try:
            conn = self.acquire()
            return update_in(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            self.release(conn)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction: commit on success, roll back on error."""
        conn = None
        try:
            conn = self.acquire()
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
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(FRIENDLY_DB_ERROR) from exc
        finally:
            self.release(conn)

    def test_connection(self):
        """Open a fresh connection to the database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def table_structure(self, table):
        """Return PRAGMA table_info rows for a known table name."""
        if table not in TABLE_NAMES:
            raise DatabaseError("Unknown table requested.")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create the user, book and user_book tables if missing and report the database status."""
    db_path = db_manager.db_path
    try:
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    except OSError as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"Database directory cannot be created: {exc}")
        return False

    if verbose:
        print(f"Database mode   : SQLite")
        print(f"Database file   : {db_path}")

    if not db_manager.test_connection():
        if verbose:
            print("Database connection: FAILED. Check the database file and permissions.")
        return False

    if verbose:
        print("Database connection: OK")

    try:
        for sql in SCHEMA_STATEMENTS:
            db_manager.execute_update(sql)
        for sql in INDEX_STATEMENTS:
            db_manager.execute_update(sql)

        if verbose:
            for table in TABLE_NAMES:
                count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
                print(f"Table '{table}': accessible ({count} rows)")
                for column in db_manager.table_structure(table):
                    flags = " PRIMARY KEY" if column.get("pk") else ""
                    print(f"    - {column['name']} {column['type']}{flags}")
        log_system_event("database_init", f"Schema verified at {db_path}")
        return True
    except DatabaseError as exc:
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False


# Create the PRD tables as soon as this module is imported.
init_database(verbose=False)
