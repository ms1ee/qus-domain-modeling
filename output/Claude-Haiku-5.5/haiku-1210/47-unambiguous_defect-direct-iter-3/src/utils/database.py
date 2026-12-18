"""SQLite database access with connection pooling, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_TIMEOUT_SECONDS, DEFAULT_DB_PATH, POOL_MAX_CONNECTIONS, ensure_directories
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"
TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails."""


TABLE_STATEMENTS = [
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
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
]


def _friendly_message(exc):
    if isinstance(exc, sqlite3.IntegrityError):
        return "a data rule was violated (duplicate or invalid value)"
    if isinstance(exc, sqlite3.OperationalError):
        return "the database is busy or unavailable"
    return "an internal database error occurred"


def _safe_close(conn):
    try:
        conn.close()
    except sqlite3.Error:
        pass


class _ConnectionPool:
    """A small thread-safe pool of SQLite connections bound to one database path."""

    def __init__(self, max_size, timeout):
        self._max_size = max_size
        self._timeout = timeout
        self._idle = queue.Queue()
        self._created = 0
        self._path = None
        self._lock = threading.Lock()

    def _connect(self, path):
        conn = sqlite3.connect(path, timeout=self._timeout, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _close_idle_locked(self):
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                return
            _safe_close(conn)
            self._created -= 1

    def acquire(self, path):
        with self._lock:
            if path != self._path:
                self._close_idle_locked()
                self._path = path
            try:
                return self._idle.get_nowait()
            except queue.Empty:
                pass
            if self._created < self._max_size:
                conn = self._connect(path)
                self._created += 1
                return conn
        return self._idle.get(timeout=self._timeout)

    def release(self, conn, path):
        with self._lock:
            if path == self._path:
                self._idle.put(conn)
                return
            self._created -= 1
        _safe_close(conn)


class Transaction:
    """Operations executed inside an explicit BEGIN IMMEDIATE transaction."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return cursor.rowcount


class DatabaseManager:
    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path
        self.default_admin_created = False
        self._pool = _ConnectionPool(POOL_MAX_CONNECTIONS, DB_TIMEOUT_SECONDS)

    def _acquire(self):
        path = self.db_path
        try:
            return self._pool.acquire(path), path
        except queue.Empty:
            raise DatabaseError("the database is busy, please try again")
        except sqlite3.Error as exc:
            log_error("connect", str(exc))
            raise DatabaseError("cannot connect to the database") from exc

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows. Returns [] on failure."""
        try:
            conn, path = self._acquire()
        except DatabaseError as exc:
            log_error("execute_query", str(exc))
            return []
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            return []
        finally:
            self._pool.release(conn, path)

    def execute_update(self, sql, params=()):
        """Run a write statement in autocommit mode. Returns affected row count.

        Raises DatabaseError on failure (the caller decides how to report it).
        """
        conn, path = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._pool.release(conn, path)

    @contextmanager
    def transaction(self):
        """Atomic block: commits on success, rolls back on any exception."""
        conn, path = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield Transaction(conn)
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._pool.release(conn, path)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False

    def ensure_schema(self):
        """Create the user, book and user_book tables if missing, plus a default admin."""
        ensure_directories()
        conn, path = self._acquire()
        try:
            for statement in TABLE_STATEMENTS:
                conn.execute(statement)
        except sqlite3.Error as exc:
            log_error("ensure_schema", str(exc))
            raise DatabaseError(_friendly_message(exc)) from exc
        finally:
            self._pool.release(conn, path)
        self._ensure_default_admin()

    def _ensure_default_admin(self):
        if self.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1"):
            return
        try:
            affected = self.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                "VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            if affected:
                self.default_admin_created = True
                log_system_event("default_admin", "Default administrator account created")
        except DatabaseError as exc:
            log_error("default_admin", str(exc))


db_manager = DatabaseManager()

try:
    db_manager.ensure_schema()
except DatabaseError as _exc:
    print(f"Warning: database schema could not be initialized: {_exc}")


def init_database():
    """Report connection status, ensure tables exist and print table structures."""
    print("=" * 60)
    print("Database initialization")
    print("  Mode   : SQLite")
    print(f"  File   : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("  Status : CONNECTION FAILED - check the database file path and permissions.")
        print("=" * 60)
        return False
    try:
        db_manager.ensure_schema()
    except DatabaseError as exc:
        print(f"  Status : schema setup failed ({exc})")
        print("=" * 60)
        return False
    print("  Status : connected; tables user, book and user_book are available.")
    for table in TABLE_NAMES:
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"\n  Table '{table}':")
        for col in columns:
            flags = []
            if col["pk"]:
                flags.append("PRIMARY KEY")
            if col["notnull"]:
                flags.append("NOT NULL")
            print(f"    - {col['name']:<14} {str(col['type']):<14} {' '.join(flags)}")
    if db_manager.default_admin_created:
        print(f"\n  Default administrator created: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD}")
        print("  Please change this password after the first login (User management > Update).")
    print("=" * 60)
    return True
