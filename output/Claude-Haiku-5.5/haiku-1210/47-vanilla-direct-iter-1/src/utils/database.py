"""SQLite access layer: connection pool, transactions, schema creation and status reporting."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database import DATABASE_CONFIG
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class DatabaseError(Exception):
    """Database failure that should be reported to the user in friendly form."""


class BusinessRuleError(Exception):
    """Raised inside a transaction to abort it with a user-facing message."""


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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class ConnectionPool:
    """Thread-safe pool that keeps idle SQLite connections for reuse."""

    def __init__(self, path, size, timeout):
        self.path = path
        self.timeout = timeout
        self._idle = queue.Queue(maxsize=max(1, size))

    def _new_connection(self):
        conn = sqlite3.connect(self.path, timeout=self.timeout, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def release(self, conn):
        try:
            self._idle.put_nowait(conn)
        except queue.Full:
            self.discard(conn)

    @staticmethod
    def discard(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def close_all(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            self.discard(conn)


class DatabaseManager:
    """Central database access object used by every service."""

    def __init__(self, db_path, pool_size=5, timeout=10):
        self.db_path = db_path
        self.pool_size = pool_size
        self.timeout = timeout
        self._pool = None
        self._pool_path = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None or self._pool_path != self.db_path:
                if self._pool is not None:
                    self._pool.close_all()
                self._pool = ConnectionPool(self.db_path, self.pool_size, self.timeout)
                self._pool_path = self.db_path
            return self._pool

    @contextmanager
    def _connection(self):
        pool = self._get_pool()
        conn = pool.acquire()
        broken = False
        try:
            yield conn
        except sqlite3.Error:
            broken = True
            raise
        finally:
            if broken:
                pool.discard(conn)
            else:
                pool.release(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows (empty list on failure)."""
        try:
            with self._connection() as conn:
                return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            log_error("query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count (0 on failure)."""
        try:
            with self._write_lock:
                with self._connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("update", f"{exc} | sql={sql}")
            return 0

    @contextmanager
    def transaction(self):
        """Atomic write block. Commits on success, rolls back on any exception."""
        with self._write_lock:
            with self._connection() as conn:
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

    def test_connection(self):
        """Open a new connection to the current database file and return True if it works."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=self.timeout)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def close(self):
        """Close all pooled connections."""
        with self._pool_lock:
            if self._pool is not None:
                self._pool.close_all()
            self._pool = None
            self._pool_path = None


def fetch_one(conn, sql, params=()):
    """Return the first row as a dict inside an open transaction, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_all(conn, sql, params=()):
    """Return all rows as dicts inside an open transaction."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


db_manager = DatabaseManager(DATABASE_CONFIG["sqlite_path"], DATABASE_CONFIG["pool_size"],
                             DATABASE_CONFIG["timeout"])


def init_database(db_path=None):
    """Create the user, book and user_book tables if missing and ensure an administrator exists."""
    if db_path:
        db_manager.db_path = db_path
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
            if admins["cnt"] == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
    except (sqlite3.Error, DatabaseError) as exc:
        log_error("database initialisation", str(exc))
        print(f"  [FAILED] Database initialisation failed. {DB_ERROR_MESSAGE}")
        return False
    log_system_event("database", f"schema verified at {db_manager.db_path}")
    return True


def get_table_columns(table):
    """Return PRAGMA table_info rows for one of the application tables."""
    if table not in ("user", "book", "user_book"):
        return []
    return db_manager.execute_query(f"PRAGMA table_info({table})")


def report_database_status():
    """Print connection status, table accessibility and table structure at startup."""
    print("Database status")
    print(f"  Engine : SQLite")
    print(f"  File   : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  [FAILED] Cannot open the database file. Check the path and file permissions.")
        return False
    print("  [OK] Connection established.")
    if not init_database():
        return False
    all_ok = True
    for table in ("user", "book", "user_book"):
        columns = get_table_columns(table)
        if not columns:
            print(f"  [FAILED] Table '{table}' is not accessible.")
            all_ok = False
            continue
        print(f"  [OK] Table '{table}' is accessible ({len(columns)} columns)")
        for col in columns:
            pk = " PRIMARY KEY" if col["pk"] else ""
            print(f"       - {col['name']:<14} {(col['type'] or 'TEXT'):<14}{pk}")
    return all_ok


init_database()
