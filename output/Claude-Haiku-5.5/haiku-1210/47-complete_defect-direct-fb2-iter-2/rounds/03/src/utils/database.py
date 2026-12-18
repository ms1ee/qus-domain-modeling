"""SQLite database access layer: connection pooling, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


DB_ERRORS = (sqlite3.Error, DatabaseError)

TABLE_NAMES = ("user", "book", "user_book")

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
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


def fetch_all(conn, sql, params=()):
    """Return all rows as a list of dictionaries."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def fetch_one(conn, sql, params=()):
    """Return the first row as a dictionary, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def scalar(conn, sql, params=()):
    """Return the first column of the first row as an int (0 if empty)."""
    row = conn.execute(sql, tuple(params)).fetchone()
    if row is None or row[0] is None:
        return 0
    return int(row[0])


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_path"]
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._created = 0
        self._lock = threading.Lock()
        self._closed = False

    # ----- connection pool -------------------------------------------------
    def _create_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.pool_size:
                conn = self._create_connection()
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("Database is busy. Please try again.") from exc

    def _release(self, conn):
        if self._closed:
            conn.close()
        else:
            self._pool.put(conn)

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and always return it to the pool."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT, rolling back on errors."""
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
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

    def close_all(self):
        """Close every pooled connection."""
        self._closed = True
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as dictionaries."""
        try:
            with self.connection() as conn:
                return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("QUERY", f"{exc} | SQL={sql}")
            raise DatabaseError(f"Query failed: {exc}") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in a transaction; returns affected rows."""
        try:
            with self.transaction() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("UPDATE", f"{exc} | SQL={sql}")
            raise DatabaseError(f"Update failed: {exc}") from exc

    def test_connection(self) -> bool:
        """Open a new connection to the database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("CONNECTION", str(exc))
            return False

    def ensure_schema(self):
        """Create the PRD tables if missing and seed the default administrator."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                conn.execute("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
                log_system_event("DEFAULT_ADMIN", f"default administrator '{DEFAULT_ADMIN_ID}' ensured")

    def initialize(self, verbose=True) -> bool:
        """Check the connection, ensure the schema and report the table structure."""
        mode = db_mode_manager.select_database_mode()
        if verbose:
            print(f"Database mode : {mode.upper()}")
            print(f"Database file : {self.db_path}")
        if not self.test_connection():
            print("[ERROR] Cannot connect to the database. Check the path and file permissions.")
            return False
        try:
            self.ensure_schema()
            for table in TABLE_NAMES:
                count = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
                if verbose:
                    print(f"[OK] Table '{table}' is accessible ({count} records)")
                    for column in self.execute_query(f"PRAGMA table_info({table})"):
                        pk = " PRIMARY KEY" if column["pk"] else ""
                        print(f"       - {column['name']} {column['type']}{pk}")
        except DB_ERRORS as exc:
            print(f"[ERROR] Database initialization failed: {exc}")
            return False
        if verbose:
            print("[OK] Database connection established.")
        return True


db_manager = DatabaseManager()


def init_database(verbose=True) -> bool:
    """Initialize the database: report connection status and table structure."""
    return db_manager.initialize(verbose=verbose)


try:
    db_manager.ensure_schema()
except Exception as exc:  # the program reports the problem later instead of crashing on import
    log_error("INIT", f"Schema initialization on import failed: {exc}")
