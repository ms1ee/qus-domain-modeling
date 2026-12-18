"""SQLite database access layer: connection pool, transactions, schema and bootstrap."""
import os
import queue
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
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName TEXT NOT NULL,
        BookId TEXT PRIMARY KEY,
        Auth TEXT NOT NULL,
        Category TEXT,
        Publisher TEXT,
        PublishTime TEXT,
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL,
        BookId TEXT NOT NULL,
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
]

TRIGGER_STATEMENTS = [
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_update AFTER UPDATE ON user
    FOR EACH ROW BEGIN
        UPDATE user SET UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = NEW.StudentId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_book_update AFTER UPDATE ON book
    FOR EACH ROW BEGIN
        UPDATE book SET UpdateTime = CURRENT_TIMESTAMP WHERE BookId = NEW.BookId;
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_user_book_update AFTER UPDATE ON user_book
    FOR EACH ROW BEGIN
        UPDATE user_book SET UpdateTime = CURRENT_TIMESTAMP
        WHERE StudentId = NEW.StudentId AND BookId = NEW.BookId;
    END
    """,
]

TABLE_NAMES = ("user", "book", "user_book")


def fetch_dicts(conn, sql, params=()):
    """Run a query on an open connection (inside a transaction) and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


class _ConnectionPool:
    """A small thread-safe pool of SQLite connections."""

    def __init__(self, path, size):
        self.path = path
        self.size = size
        self._queue = queue.Queue(maxsize=size)
        self._created = 0
        self._lock = threading.Lock()

    def _new_connection(self):
        conn = sqlite3.connect(
            self.path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN for transactions
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._queue.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._created < self.size:
                self._created += 1
                try:
                    return self._new_connection()
                except Exception:
                    self._created -= 1
                    raise
        return self._queue.get(timeout=DB_TIMEOUT_SECONDS)

    def release(self, conn):
        try:
            self._queue.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        while True:
            try:
                conn = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._lock:
            self._created = 0


class DatabaseManager:
    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = None
        self._pool_lock = threading.RLock()
        self._write_lock = threading.RLock()

    # ----- pool and path management -------------------------------------
    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool.path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                try:
                    os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
                except OSError as exc:
                    raise DatabaseError(f"Cannot create database directory: {exc}") from exc
                self._pool = _ConnectionPool(self.db_path, DB_POOL_SIZE)
            return self._pool

    def close_all(self):
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
                self._pool = None

    def set_db_path(self, path):
        if path != self.db_path:
            self.close_all()
            self.db_path = path
        self.init_tables()

    # ----- query helpers -------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        pool = self._get_pool()
        conn = None
        try:
            conn = pool.acquire()
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, queue.Empty, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc
        finally:
            if conn is not None:
                pool.release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        pool = self._get_pool()
        with self._write_lock:
            conn = None
            try:
                conn = pool.acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except (sqlite3.Error, queue.Empty, OSError) as exc:
                log_error("execute_update", f"{exc} | sql={sql}")
                raise DatabaseError(f"Database update failed: {exc}") from exc
            finally:
                if conn is not None:
                    pool.release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextmanager
    def transaction(self):
        """Atomic unit of work. Yields a connection; commits on success, rolls back on error."""
        pool = self._get_pool()
        with self._write_lock:
            conn = None
            try:
                conn = pool.acquire()
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                conn.execute("COMMIT")
            except (sqlite3.Error, queue.Empty, OSError) as exc:
                if conn is not None:
                    self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            finally:
                if conn is not None:
                    pool.release(conn)

    # ----- schema and diagnostics ---------------------------------------
    def init_tables(self):
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS + TRIGGER_STATEMENTS:
                conn.execute(statement)

    def describe_table(self, table_name):
        if table_name not in TABLE_NAMES:
            return []
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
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


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def ensure_default_admin():
    """Create the default administrator account when the user table is empty."""
    rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
    if rows and int(rows[0]["cnt"]) == 0:
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        log_system_event("DEFAULT_ADMIN", f"default administrator '{DEFAULT_ADMIN_ID}' created")
        return True
    return False


def init_database():
    """Check the connection, make sure the tables exist and print the table structure."""
    ensure_directories()
    print("Database mode: SQLite")
    print(f"Database file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED. Check the data directory permissions.")
        return False
    print("Database connection: OK")
    try:
        db_manager.init_tables()
        created_admin = ensure_default_admin()
        for table in TABLE_NAMES:
            columns = db_manager.describe_table(table)
            print(f"Table '{table}' ({len(columns)} columns):")
            for column in columns:
                flag = " PRIMARY KEY" if column.get("pk") else ""
                print(f"    {column['name']:<14} {column['type'] or 'TEXT':<12}{flag}")
        if created_admin:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}' / password "
                  f"'{DEFAULT_ADMIN_PASSWORD}'. Please change this password.")
        log_system_event("DATABASE_INIT", f"database ready at {db_manager.db_path}")
        return True
    except DatabaseError as exc:
        print(f"Database initialization failed: {exc}")
        return False


def _bootstrap_on_import():
    try:
        db_manager.init_tables()
        ensure_default_admin()
    except Exception as exc:  # the import must never crash the program
        log_error("bootstrap", str(exc))


_bootstrap_on_import()
