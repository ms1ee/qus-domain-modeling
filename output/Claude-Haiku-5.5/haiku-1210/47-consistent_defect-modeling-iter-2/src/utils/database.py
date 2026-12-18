"""SQLite connection pool, parameterised query helpers, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    DEFAULT_DB_PATH,
    POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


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
    # RecordId is used instead of a composite key so that a user may hold up to two
    # borrowed copies of the same book (one row per copy / reservation).
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)

TABLE_NAMES = ("user", "book", "user_book")


class Transaction:
    """Wraps a connection that is inside an explicit BEGIN IMMEDIATE transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        """Run a SELECT inside the transaction and return a list of dicts."""
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [dict(row) for row in rows]

    def update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE inside the transaction and return the affected row count."""
        return self._conn.execute(sql, tuple(params)).rowcount


def _safe_rollback(conn):
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Connection pool and query helpers for the SQLite database."""

    def __init__(self, db_path=DEFAULT_DB_PATH, pool_size=POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._idle = queue.Queue()
        self._lock = threading.RLock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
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

    def _acquire(self):
        """Return a (path, connection) pair from the pool or open a new one."""
        with self._lock:
            path = self.db_path
            while True:
                try:
                    cached_path, conn = self._idle.get_nowait()
                except queue.Empty:
                    break
                if cached_path == path:
                    return path, conn
                conn.close()
        try:
            return path, self._connect(path)
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", f"{path}: {exc}")
            raise DatabaseError(
                "Unable to connect to the database. Please check the database file and its permissions."
            ) from exc

    def _release(self, item):
        path, conn = item
        with self._lock:
            if path == self.db_path and self._idle.qsize() < self._pool_size:
                self._idle.put_nowait(item)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection. Connections are reopened lazily on next use."""
        with self._lock:
            while True:
                try:
                    _, conn = self._idle.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Execute a SELECT with '?' placeholders and return a list of dicts keyed by column name."""
        item = self._acquire()
        try:
            rows = item[1].execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql}")
            raise DatabaseError("A database query failed. Please try again.") from exc
        finally:
            self._release(item)

    def execute_update(self, sql, params=()):
        """Execute an INSERT/UPDATE/DELETE statement and return the affected row count."""
        item = self._acquire()
        try:
            with self._write_lock:
                cursor = item[1].execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql}")
            raise DatabaseError("The database update failed. No changes were saved.") from exc
        finally:
            self._release(item)

    @contextlib.contextmanager
    def transaction(self):
        """Run a block atomically. Commits on normal exit and rolls back on any exception.

        Inside the block use only the yielded Transaction object for database access.
        """
        with self._write_lock:
            item = self._acquire()
            conn = item[1]
            try:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        yield Transaction(conn)
                    except BaseException:
                        _safe_rollback(conn)
                        raise
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    _safe_rollback(conn)
                    log_error("DB_TRANSACTION", str(exc))
                    raise DatabaseError(
                        "The operation could not be completed due to a database error. No changes were saved."
                    ) from exc
            finally:
                self._release(item)

    def test_connection(self):
        """Open a new connection to the current database path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST_CONNECTION", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def get_table_structure():
    """Return {table_name: [column info dicts]} for the PRD tables."""
    structure = {}
    for table in TABLE_NAMES:
        structure[table] = db_manager.execute_query(f"PRAGMA table_info({table})")
    return structure


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["cnt"]) == 0:
        existing = db_manager.execute_query(
            "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
        )
        if not existing:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            print(f"[INFO] Default administrator created: ID '{DEFAULT_ADMIN_ID}'. "
                  f"Please change its password after the first login.")
            log_system_event("DEFAULT_ADMIN", f"Created default administrator '{DEFAULT_ADMIN_ID}'")


def init_database(verbose=True):
    """Create the PRD tables if missing, verify connectivity and optionally print table structure."""
    try:
        ensure_directories()
    except OSError as exc:
        log_error("INIT_DATABASE", str(exc))
        if verbose:
            print(f"[ERROR] Cannot create output directories: {exc}")
        return False

    if not db_manager.test_connection():
        if verbose:
            print(f"[ERROR] Database connection FAILED: {db_manager.db_path}")
        return False

    try:
        for statement in SCHEMA_STATEMENTS:
            db_manager.execute_update(statement)
        _ensure_default_admin()
        structure = get_table_structure()
    except DatabaseError as exc:
        if verbose:
            print(f"[ERROR] Database initialisation failed: {exc}")
        return False

    if verbose:
        print(f"[OK] Database connection established: {db_manager.db_path}")
        for table, columns in structure.items():
            print(f"[INFO] Table '{table}' ({len(columns)} columns):")
            for column in columns:
                print(f"         - {column['name']} {column['type']}"
                      f"{' PRIMARY KEY' if column['pk'] else ''}")
    log_system_event("DATABASE_INIT", f"Database ready at {db_manager.db_path}")
    return True


# Create the tables on import (silently); main.py reports the status explicitly.
try:
    init_database(verbose=False)
except Exception as _exc:  # never let import-time initialisation crash the program
    log_error("IMPORT_INIT_DATABASE", repr(_exc))
