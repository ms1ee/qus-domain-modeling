"""SQLite access layer: connection pool, parameterised queries and transactions."""
import sqlite3
import threading

from config.settings import (
    DB_PATH,
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails. Details are logged, not shown to users."""


SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0,
        tel VARCHAR(30),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        Id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an open connection and return rows as dicts."""
    cursor = conn.execute(sql, tuple(params))
    columns = [item[0] for item in cursor.description] if cursor.description else []
    return [dict(zip(columns, tuple(row))) for row in cursor.fetchall()]


def fetch_one(conn, sql, params=()):
    rows = fetch_all(conn, sql, params)
    return rows[0] if rows else None


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._idle = []
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection management -------------------------------------------
    @staticmethod
    def _open(path):
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        path = self.db_path
        with self._pool_lock:
            while self._idle:
                cached_path, conn = self._idle.pop()
                if cached_path == path:
                    return path, conn
                conn.close()
        return path, self._open(path)

    def _release(self, path, conn):
        with self._pool_lock:
            if len(self._idle) < self._pool_size:
                self._idle.append((path, conn))
                return
        conn.close()

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @staticmethod
    def _wrap(operation, exc):
        log_error(f"database {operation}", f"{type(exc).__name__}: {exc}")
        return DatabaseError(f"database {operation} failed")

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT with '?' placeholders and return a list of dicts."""
        path = conn = None
        try:
            path, conn = self._acquire()
            return fetch_all(conn, sql, params)
        except sqlite3.Error as exc:
            raise self._wrap("query", exc) from exc
        finally:
            if conn is not None:
                self._release(path, conn)

    def execute_update(self, sql, params=()):
        """Run INSERT/UPDATE/DELETE in autocommit mode and return the affected row count."""
        with self._write_lock:
            path = conn = None
            try:
                path, conn = self._acquire()
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
            except sqlite3.Error as exc:
                raise self._wrap("update", exc) from exc
            finally:
                if conn is not None:
                    self._release(path, conn)

    def run_in_transaction(self, func):
        """Run func(conn) inside BEGIN IMMEDIATE ... COMMIT, rolling back on error."""
        with self._write_lock:
            path = conn = None
            try:
                path, conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                result = func(conn)
                conn.execute("COMMIT")
                return result
            except BaseException as exc:
                if conn is not None:
                    self._rollback(conn)
                if isinstance(exc, sqlite3.Error):
                    raise self._wrap("transaction", exc) from exc
                raise
            finally:
                if conn is not None:
                    self._release(path, conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("connection test", f"{type(exc).__name__}: {exc}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def get_table_structure(self, table):
        if table not in TABLE_NAMES:
            raise ValueError("unknown table")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def _create_schema(conn):
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    admins = fetch_one(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if admins["c"] > 0:
        return False
    if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)):
        return False
    conn.execute(
        "INSERT INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
        (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    return True


def init_database():
    """Create the user, book and user_book tables if missing. Returns True on success."""
    ensure_directories()
    if not db_manager.test_connection():
        print(f"[Database] Cannot connect to {db_manager.db_path}")
        return False
    try:
        seeded = db_manager.run_in_transaction(_create_schema)
    except DatabaseError:
        print("[Database] Initialization failed. See logs/system.log for details.")
        return False
    if seeded:
        print(f"[Database] Default administrator created: {DEFAULT_ADMIN_ID} / {DEFAULT_ADMIN_PASSWORD}"
              " (please change this password).")
    log_system_event("database initialised", f"file={db_manager.db_path}")
    return True


def report_database_status():
    """Print connection status, table accessibility and table structures."""
    connected = db_manager.test_connection()
    print(f"[Database] Mode: SQLite | File: {db_manager.db_path}")
    print(f"[Database] Connection status: {'OK' if connected else 'FAILED'}")
    if not connected:
        return False
    for table in TABLE_NAMES:
        try:
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
            print(f"[Database] Table '{table}' is accessible ({count} record(s)). Structure:")
            for column in db_manager.get_table_structure(table):
                flags = " PRIMARY KEY" if column["pk"] else ""
                flags += " NOT NULL" if column["notnull"] else ""
                print(f"      - {column['name']} {column['type'] or 'TEXT'}{flags}")
        except DatabaseError:
            print(f"[Database] Table '{table}' is NOT accessible. See logs/system.log.")
    return True


init_database()
