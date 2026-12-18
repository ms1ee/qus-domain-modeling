"""SQLite connection pool, transaction helpers and schema initialization."""
import os
import sqlite3
import threading
from contextlib import contextmanager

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
    """Raised when a database operation fails."""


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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId)
    )""",
    """CREATE TABLE IF NOT EXISTS borrow_history (
        HistoryId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE
    )""",
)

TABLE_NAMES = ("user", "book", "user_book", "borrow_history")


def query_rows(conn, sql, params=()):
    """Run a SELECT on an open connection and return a list of dicts."""
    cursor = conn.execute(sql, tuple(params))
    return [dict(row) for row in cursor.fetchall()]


def scalar(conn, sql, params=()):
    """Run a query on an open connection and return the first column of the first row."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row is not None else 0


class DatabaseManager:
    """Thread-safe SQLite connection pool with transaction support."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._idle = []
        self._created = 0
        self._cond = threading.Condition()

    # ----- connection management -----
    def _connect(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _acquire(self):
        path = self.db_path
        with self._cond:
            while True:
                while self._idle:
                    idle_path, conn = self._idle.pop()
                    if idle_path == path:
                        return path, conn
                    self._close_quietly(conn)
                    self._created -= 1
                if self._created < self.pool_size:
                    self._created += 1
                    break
                self._cond.wait()
        try:
            return path, self._connect(path)
        except (OSError, sqlite3.Error) as exc:
            with self._cond:
                self._created -= 1
                self._cond.notify()
            log_error("db_connect", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc

    def _release(self, path, conn):
        with self._cond:
            if path == self.db_path:
                self._idle.append((path, conn))
            else:
                self._close_quietly(conn)
                self._created -= 1
            self._cond.notify()

    @contextmanager
    def _use(self):
        path, conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(path, conn)

    def close_all(self):
        """Close all idle pooled connections."""
        with self._cond:
            idle = self._idle
            self._idle = []
            self._created -= len(idle)
            self._cond.notify_all()
        for _, conn in idle:
            self._close_quietly(conn)

    # ----- public API -----
    @staticmethod
    def _fail(operation, sql, exc):
        log_error(operation, f"{exc} | SQL: {sql}")
        raise DatabaseError(f"Database error: {exc}") from exc

    def execute_query(self, sql, params=()):
        """Execute a SELECT with '?' placeholders and return a list of dicts."""
        with self._use() as conn:
            try:
                return query_rows(conn, sql, params)
            except sqlite3.Error as exc:
                self._fail("execute_query", sql, exc)

    def execute_update(self, sql, params=()):
        """Execute a single INSERT/UPDATE/DELETE statement and return the affected row count."""
        with self._use() as conn:
            try:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                self._fail("execute_update", sql, exc)

    @contextmanager
    def transaction(self):
        """Run a group of statements atomically. Commits on success, rolls back on error."""
        path, conn = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                self._rollback_quietly(conn)
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                    raise DatabaseError(f"Transaction failed and was rolled back: {exc}") from exc
                raise
        finally:
            self._release(path, conn)

    @staticmethod
    def _rollback_quietly(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query. Returns True on success."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (OSError, sqlite3.Error) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def describe_tables():
    """Return a human-readable description of the PRD tables and their row counts."""
    lines = []
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        except DatabaseError as exc:
            lines.append(f"  Table '{table}': unavailable ({exc})")
            continue
        lines.append(f"  Table '{table}' ({count} row(s)):")
        for column in columns:
            primary = " PRIMARY KEY" if column["pk"] else ""
            required = " NOT NULL" if column["notnull"] else ""
            lines.append(f"      {column['name']:<14} {(column['type'] or 'TEXT'):<12}{primary}{required}")
    return "\n".join(lines)


def init_database(verbose=True):
    """Create the PRD tables if missing and seed a default administrator when none exists.

    Returns True when the database is ready, False otherwise.
    """
    seeded = False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
            if admin_count == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                seeded = True
    except DatabaseError as exc:
        if verbose:
            print(f"[Error] Database initialization failed: {exc}")
        return False

    if seeded:
        log_system_event("ADMIN_SEEDED", f"Default administrator {DEFAULT_ADMIN_ID} created")
        print(f"[Info] Default administrator created - Student ID: {DEFAULT_ADMIN_ID}, "
              f"Password: {DEFAULT_ADMIN_PASSWORD}. Please change it after first login.")

    if verbose:
        connected = db_manager.test_connection()
        print(f"[Database] Mode: SQLite | File: {db_manager.db_path}")
        print(f"[Database] Connection status: {'CONNECTED' if connected else 'FAILED'}")
        print("[Database] Table structure:")
        print(describe_tables())
    return True


# Ensure the PRD tables exist whenever this module is imported.
init_database(verbose=False)
