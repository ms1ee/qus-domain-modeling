"""SQLite database access layer.

Provides a connection pool, parameterised queries and transactions.
Importing this module creates the PRD tables (user, book, user_book) when missing.
"""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DATABASE_CONFIG, DEFAULT_ADMIN, FILE_PATHS, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

GENERIC_DB_MESSAGE = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Database failure; the message is safe to show to end users."""


class TransactionAbort(Exception):
    """Raised inside a transaction to roll back and report a business-rule failure."""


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
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


def _rows_to_dicts(cursor):
    if cursor.description is None:
        return []
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def _safe_close(conn):
    if conn is None:
        return
    try:
        conn.close()
    except sqlite3.Error:
        pass


def _rollback(conn):
    try:
        conn.rollback()
    except sqlite3.Error:
        pass


class Transaction:
    """Handle passed to transaction bodies; all statements share one connection."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.cursor()
        cursor.execute(sql, tuple(params))
        return _rows_to_dicts(cursor)

    def execute(self, sql, params=()):
        cursor = self._conn.cursor()
        cursor.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path, pool_size=5):
        self._db_path = db_path
        self._pool_size = pool_size
        self._pool = queue.Queue()
        self._pool_lock = threading.Lock()
        self.write_lock = threading.RLock()

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._pool_lock:
            self._db_path = value
            while True:
                try:
                    _, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                _safe_close(conn)

    def _open(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DATABASE_CONFIG["busy_timeout_seconds"], check_same_thread=False)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._pool_lock:
            current = self._db_path
            while True:
                try:
                    path, conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                if path == current:
                    return path, conn
                _safe_close(conn)
        return current, self._open(current)

    def _release(self, path, conn, healthy):
        if healthy:
            with self._pool_lock:
                if path == self._db_path and self._pool.qsize() < self._pool_size:
                    self._pool.put((path, conn))
                    return
        _safe_close(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        path, conn = self._acquire()
        healthy = False
        try:
            cursor = conn.cursor()
            cursor.execute(sql, tuple(params))
            rows = _rows_to_dicts(cursor)
            healthy = True
            return rows
        except sqlite3.Error as exc:
            log_error("database_query", f"{exc} | sql={sql}")
            raise DatabaseError(GENERIC_DB_MESSAGE) from exc
        finally:
            if not healthy:
                _rollback(conn)
            self._release(path, conn, healthy)

    def execute_update(self, sql, params=()):
        """Run a write statement in its own committed transaction. Returns rowcount."""
        with self.write_lock:
            path, conn = self._acquire()
            healthy = False
            try:
                cursor = conn.cursor()
                cursor.execute(sql, tuple(params))
                conn.commit()
                healthy = True
                return cursor.rowcount
            except sqlite3.Error as exc:
                log_error("database_update", f"{exc} | sql={sql}")
                raise DatabaseError(GENERIC_DB_MESSAGE) from exc
            finally:
                if not healthy:
                    _rollback(conn)
                self._release(path, conn, healthy)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically. Raise TransactionAbort inside to roll back with a message."""
        with self.write_lock:
            path, conn = self._acquire()
            healthy = False
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield Transaction(conn)
                conn.commit()
                healthy = True
            except TransactionAbort:
                _rollback(conn)
                healthy = True
                raise
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(GENERIC_DB_MESSAGE) from exc
            except Exception as exc:
                log_error("transaction", f"{type(exc).__name__}: {exc}")
                raise
            finally:
                if not healthy:
                    _rollback(conn)
                self._release(path, conn, healthy)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._open(self._db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            _safe_close(conn)


db_manager = DatabaseManager(FILE_PATHS["sqlite_db"], DATABASE_CONFIG["pool_size"])


def create_tables():
    """Create the user, book and user_book tables if they do not exist."""
    with db_manager.transaction() as tx:
        for statement in SCHEMA_STATEMENTS:
            tx.execute(statement)


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["c"] or 0) > 0:
        return False
    db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (
            DEFAULT_ADMIN["student_id"],
            DEFAULT_ADMIN["name"],
            encryptor.md5_hash(DEFAULT_ADMIN["password"]),
        ),
    )
    return True


def init_database(verbose=True):
    """Create tables, check connectivity, print table structures and ensure an administrator exists."""
    ensure_directories()
    try:
        create_tables()
    except DatabaseError as exc:
        print(f"[DB] Failed to initialize tables: {exc}")
        return False

    connected = db_manager.test_connection()
    print(f"[DB] SQLite database file: {db_manager.db_path}")
    print(f"[DB] Connection status: {'CONNECTED' if connected else 'FAILED'}")
    if verbose and connected:
        for table in TABLE_NAMES:
            try:
                columns = db_manager.execute_query(f"PRAGMA table_info({table})")
                description = ", ".join(f"{c['name']} {c['type']}" for c in columns)
                print(f"[DB] Table '{table}': {description}")
            except DatabaseError as exc:
                print(f"[DB] Could not read structure of '{table}': {exc}")

    try:
        if _ensure_default_admin():
            print("[DB] Default administrator created: student ID 'admin', password 'admin123'. "
                  "Change this password after first login.")
    except DatabaseError as exc:
        print(f"[DB] Could not verify administrator account: {exc}")

    log_system_event("DATABASE_INIT", f"Initialization finished; connected={connected}")
    return connected


def _bootstrap_on_import():
    try:
        ensure_directories()
        create_tables()
    except (DatabaseError, OSError) as exc:
        print(f"[DB] Warning: could not create tables on import: {exc}")


_bootstrap_on_import()
