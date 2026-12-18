"""SQLite database access: connection pool, transactions and schema setup."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import FILE_PATHS, LIBRARY_SETTINGS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

# user_book has no natural primary key in the PRD, so RecordId is added for SQLite.
# BorrowState is stored as INT (0/1) because SQLite has no BIT(1) type.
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
        BookId VARCHAR(30) PRIMARY KEY,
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId) ON DELETE CASCADE,
        BookId VARCHAR(30) NOT NULL REFERENCES book (BookId) ON DELETE CASCADE,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INT DEFAULT 0,
        BookingState INT DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseManager:
    """Provides pooled SQLite connections, queries, updates and transactions."""

    def __init__(self, db_path, pool_size=5):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._tx_lock = threading.Lock()

    def reconfigure(self, db_path):
        """Switch to another database file, closing pooled connections first."""
        self.close_all()
        self.db_path = db_path

    def _new_connection(self):
        directory = os.path.dirname(self.db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                               isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._new_connection()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    def close_all(self):
        """Close every pooled connection."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dictionaries."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            return []

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement. Returns the affected row count.

        Raises sqlite3.Error or OSError on failure (after logging it).
        """
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise

    @contextmanager
    def transaction(self):
        """Run a block inside an exclusive transaction (ACID, write lock)."""
        with self._tx_lock:
            with self.connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                except BaseException:
                    self._rollback(conn)
                    raise
                else:
                    try:
                        conn.execute("COMMIT")
                    except sqlite3.Error:
                        self._rollback(conn)
                        raise

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def test_connection(self):
        """Open a new connection to the current database file and run a probe query."""
        try:
            directory = os.path.dirname(self.db_path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False


db_manager = DatabaseManager(FILE_PATHS["db_file"], LIBRARY_SETTINGS["db_pool_size"])


def _ensure_default_admin(conn):
    """Create the default administrator account if no administrator exists."""
    row = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()
    if row["c"] > 0:
        return
    settings = LIBRARY_SETTINGS
    conn.execute(
        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL) "
        "ON CONFLICT(StudentId) DO UPDATE SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP",
        (settings["default_admin_id"], settings["default_admin_name"],
         encryptor.md5_hash(settings["default_admin_password"])),
    )
    log_system_event("DEFAULT_ADMIN", f"default administrator '{settings['default_admin_id']}' ensured")


def init_database(verbose=False):
    """Create the PRD tables if they are missing. Returns True on success."""
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            for statement in INDEX_STATEMENTS:
                conn.execute(statement)
            _ensure_default_admin(conn)
        return True
    except Exception as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[ERROR] Database initialisation failed: {exc}")
        return False


def report_database_status():
    """Print the connection status and the structure of the PRD tables."""
    print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"[ERROR] Cannot connect to the SQLite database at {db_manager.db_path}")
        return False
    print(f"[OK] Connected to SQLite database: {db_manager.db_path}")
    for table in TABLE_NAMES:
        exists = db_manager.execute_query(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (table,))
        if not exists:
            print(f"[ERROR] Table '{table}' is missing.")
            continue
        columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        print(f"[OK] Table '{table}' is accessible ({len(columns)} columns):")
        for col in columns:
            flag = " PRIMARY KEY" if col["pk"] else ""
            print(f"       - {col['name']:<14} {col['type']:<14}{flag}")
    return True


# Creating the PRD tables happens when this module is imported.
init_database()
