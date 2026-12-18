"""SQLite access layer with a connection pool, transactions and schema setup."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (
    DB_FILE,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails."""


class TransactionRejected(Exception):
    """Raised inside a transaction to roll back a business-rule rejection."""


# SQLite equivalents of the PRD tables. BIT(1) is stored as INTEGER 0/1.
# user_book gets a surrogate RecordId key so individual records can be updated.
SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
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
        NumStorage INT DEFAULT 0,
        NumCanBorrow INT DEFAULT 0,
        NumBookinged INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE ON UPDATE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE ON UPDATE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseManager:
    """Pooled SQLite connections with parameterized queries and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.write_lock = threading.RLock()
        self._pool = queue.Queue()
        self._pool_lock = threading.Lock()
        self._pool_path = None

    @staticmethod
    def _open(path):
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
    def _close_conn(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _drain_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            self._close_conn(conn)

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open(self.db_path)

    def _release(self, conn):
        if conn is None:
            return
        if self._pool.qsize() < DB_POOL_SIZE:
            self._pool.put(conn)
        else:
            self._close_conn(conn)

    def close_all(self):
        """Close all pooled connections (used on shutdown and before restores)."""
        with self._pool_lock:
            self._drain_pool()

    @staticmethod
    def _rollback(conn):
        if conn is not None and conn.in_transaction:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass

    def query_on(self, conn, sql, params=()):
        """Run a SELECT on the given connection and return a list of dicts."""
        cursor = conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update_on(self, conn, sql, params=()):
        """Run a write statement on the given connection and return rowcount."""
        cursor = conn.execute(sql, tuple(params))
        return cursor.rowcount

    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        conn = None
        try:
            conn = self._acquire()
            return self.query_on(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | SQL={sql}")
            raise DatabaseError(f"Database error: {exc}") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a write statement and return the affected row count."""
        with self.write_lock:
            conn = None
            try:
                conn = self._acquire()
                return self.update_on(conn, sql, params)
            except sqlite3.Error as exc:
                log_error("update", f"{exc} | SQL={sql}")
                raise DatabaseError(f"Database error: {exc}") from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (rolled back on error)."""
        with self.write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(f"Database error: {exc}") from exc
            except BaseException:
                self._rollback(conn)
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager(DB_FILE)


def _ensure_default_admin():
    rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
    if rows and rows[0]["cnt"] == 0:
        exists = db_manager.execute_query("SELECT 1 AS x FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if exists:
            log_system_event("ADMIN_BOOTSTRAP", "No administrator found and the default ID is taken; skipped")
            return
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        log_system_event("ADMIN_BOOTSTRAP", f"Default administrator '{DEFAULT_ADMIN_ID}' created")
        print(f"Default administrator account created (student ID: {DEFAULT_ADMIN_ID}). "
              "Its initial password is defined in config/settings.py.")


def describe_tables():
    """Return a human-readable description of the user, book and user_book tables."""
    lines = []
    for table in ("user", "book", "user_book"):
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError as exc:
            lines.append(f"Table '{table}': unavailable ({exc})")
            continue
        lines.append(f"Table '{table}':")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            lines.append(f"    {col['name']:<16} {str(col['type']):<14} {' '.join(flags)}")
    return "\n".join(lines)


def init_database(verbose=False):
    """Create the PRD tables if missing and ensure a default administrator exists.

    Returns True when the database is ready. Prints status when verbose is True
    or when initialization fails.
    """
    ensure_directories()
    if not db_manager.test_connection():
        print(f"Database connection FAILED: cannot open '{db_manager.db_path}'.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        _ensure_default_admin()
    except DatabaseError as exc:
        print(f"Database initialization failed: {exc}")
        return False
    if verbose:
        print(f"Database connection OK: {db_manager.db_path}")
        print(describe_tables())
    log_system_event("DATABASE_INIT", "Schema verified")
    return True


init_database()
