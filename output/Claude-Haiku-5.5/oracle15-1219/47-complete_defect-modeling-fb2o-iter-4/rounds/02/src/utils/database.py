"""SQLite database access layer with connection pooling and transactions."""
import contextlib
import sqlite3
import threading

from config.settings import DB_PATH, POOL_SIZE, ensure_directories
from utils.encrypt import encryptor
from utils.errors import DatabaseError
from utils.logger import log_error, log_system_event

DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

TABLE_NAMES = ("user", "book", "user_book")

CREATE_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INT DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INT DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INT DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INT DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INT DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


def fetch_rows(conn, sql, params=()):
    """Run a query on an existing connection and return a list of dicts."""
    cursor = conn.execute(sql, tuple(params))
    return [dict(row) for row in cursor.fetchall()]


def exec_stmt(conn, sql, params=()):
    """Run a statement on an existing connection and return the affected row count."""
    cursor = conn.execute(sql, tuple(params))
    return cursor.rowcount


class DatabaseManager:
    """Manages a pool of SQLite connections and provides safe execution helpers."""

    def __init__(self, db_path=DB_PATH, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._idle = []
        self._pool_path = None
        self._lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _open(self, path):
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._close_idle_locked()
                self._pool_path = self.db_path
            if self._idle:
                return self._idle.pop()
            path = self.db_path
        try:
            return self._open(path)
        except sqlite3.Error as exc:
            log_error("database_connect", str(exc))
            raise DatabaseError(
                "Unable to connect to the database. Please check the database file and try again."
            ) from exc

    def _release(self, conn, reusable=True):
        if reusable:
            with self._lock:
                if self._pool_path == self.db_path and len(self._idle) < self.pool_size:
                    self._idle.append(conn)
                    return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _close_idle_locked(self):
        for conn in self._idle:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._idle = []

    def close_all(self):
        """Close all pooled connections."""
        with self._lock:
            self._close_idle_locked()
            self._pool_path = None

    @contextlib.contextmanager
    def connection(self):
        """Context manager that borrows a pooled connection and returns it afterwards."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    # ----- execution helpers ----------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            with self.connection() as conn:
                return fetch_rows(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("database_query", str(exc))
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        try:
            with self.connection() as conn:
                return exec_stmt(conn, sql, params)
        except sqlite3.Error as exc:
            log_error("database_update", str(exc))
            raise DatabaseError("A database error occurred while saving data. No changes were made.") from exc

    def run_in_transaction(self, func, *args, **kwargs):
        """Run func(conn, *args) inside BEGIN IMMEDIATE ... COMMIT, rolling back on any error."""
        try:
            conn = self._acquire()
        except DatabaseError:
            raise
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                result = func(conn, *args, **kwargs)
                conn.execute("COMMIT")
                return result
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("database_transaction", str(exc))
            raise DatabaseError(
                "The operation could not be completed due to a database error. No changes were saved."
            ) from exc
        finally:
            self._release(conn)

    def test_connection(self) -> bool:
        """Open a fresh connection to the current database path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass

    def get_table_info(self, table):
        """Return PRAGMA table_info rows for a table (table name must be trusted)."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager(DB_PATH)


def init_database(verbose=True) -> bool:
    """Create the PRD tables if missing and ensure a default administrator exists."""
    ensure_directories()
    if not db_manager.test_connection():
        if verbose:
            print("[Database] Connection failed. Check the database path and permissions.")
        return False
    try:
        with db_manager.connection() as conn:
            for statement in CREATE_STATEMENTS:
                conn.execute(statement)
        admin_rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        if admin_rows and int(admin_rows[0]["cnt"]) == 0:
            db_manager.execute_update(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("init_database", "Default administrator account created")
            if verbose:
                print("[Database] Default administrator created (ID: admin). Change its password after first login.")
        return True
    except DatabaseError as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[Database] Initialization failed: {exc}")
        return False


def report_database_status() -> bool:
    """Print connection status and table structures. Returns True when all tables are accessible."""
    print("[Database] Mode: SQLite")
    print(f"[Database] File: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Database] Connection: FAILED")
        return False
    print("[Database] Connection: OK")
    if not init_database(verbose=False):
        print("[Database] Table initialization failed.")
        return False
    all_ok = True
    for table in TABLE_NAMES:
        try:
            info = db_manager.get_table_info(table)
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
        except DatabaseError as exc:
            print(f"[Database] Table '{table}' could not be accessed: {exc}")
            all_ok = False
            continue
        print(f"[Database] Table '{table}' accessible, {count} row(s). Structure:")
        for column in info:
            pk = " PRIMARY KEY" if column.get("pk") else ""
            print(f"      - {column['name']:<14} {column['type']:<14}{pk}")
    return all_ok


init_database_at_import = None
try:
    init_database(verbose=False)
except Exception as _exc:  # never let initialization crash the import
    log_error("init_database_import", repr(_exc))
