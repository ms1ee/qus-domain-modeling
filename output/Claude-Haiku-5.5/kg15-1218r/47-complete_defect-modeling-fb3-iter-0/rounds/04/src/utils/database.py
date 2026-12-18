"""SQLite database access layer: connection pool, queries, updates and transactions."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

# Errors that the service layer converts into friendly messages.
DB_ERRORS = (sqlite3.Error, OSError)

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS user (
    StudentId TEXT PRIMARY KEY,
    Name TEXT NOT NULL,
    Password TEXT NOT NULL,
    IsAdmin INTEGER DEFAULT 0,
    tel TEXT,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS book (
    BookName TEXT NOT NULL,
    BookId TEXT PRIMARY KEY,
    Auth TEXT NOT NULL,
    Category TEXT,
    Publisher TEXT,
    PublishTime DATE,
    NumStorage INTEGER DEFAULT 0,
    NumCanBorrow INTEGER DEFAULT 0,
    NumBookinged INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_book (
    RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
    StudentId TEXT NOT NULL REFERENCES user(StudentId),
    BookId TEXT NOT NULL REFERENCES book(BookId),
    BorrowTime DATE NOT NULL,
    ReturnTime DATE,
    BorrowState INTEGER DEFAULT 0,
    BookingState INTEGER DEFAULT 0,
    CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId);
"""


def _rollback(conn):
    try:
        conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/update helpers."""

    def __init__(self, db_path=None, pool_size=POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["database_file"]
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_owner = self.db_path
        self._write_lock = threading.RLock()
        self._pool_lock = threading.Lock()

    # ----- connection management -----
    def _open(self):
        ensure_directories()
        conn = sqlite3.connect(
            self.db_path, timeout=10, check_same_thread=False, isolation_level=None
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def reset_pool(self):
        """Close all pooled connections and bind the pool to the current db_path."""
        with self._pool_lock:
            while True:
                try:
                    conn = self._pool.get_nowait()
                except queue.Empty:
                    break
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._pool_owner = self.db_path

    def _acquire(self):
        if self._pool_owner != self.db_path:
            self.reset_pool()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._open()

    def _release(self, conn):
        try:
            if self._pool_owner != self.db_path:
                conn.close()
                return
            self._pool.put_nowait(conn)
        except (queue.Full, sqlite3.Error):
            try:
                conn.close()
            except sqlite3.Error:
                pass

    # ----- public API -----
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts (column name -> value)."""
        conn = None
        try:
            conn = self._acquire()
            return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except DB_ERRORS as exc:
            log_error("query", f"{exc} | sql={sql}")
            return []
        finally:
            if conn is not None:
                self._release(conn)

    def scalar(self, sql, params=(), default=0):
        """Return the first column of the first row, or default."""
        rows = self.execute_query(sql, params)
        if not rows:
            return default
        value = list(rows[0].values())[0]
        return default if value is None else value

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE inside its own transaction.

        Returns the number of affected rows. Raises DB_ERRORS on failure.
        """
        with self._write_lock:
            conn = None
            try:
                conn = self._acquire()
                conn.execute("BEGIN IMMEDIATE")
                try:
                    rowcount = conn.execute(sql, tuple(params)).rowcount
                    conn.execute("COMMIT")
                except BaseException:
                    _rollback(conn)
                    raise
                return rowcount
            except DB_ERRORS as exc:
                log_error("update", f"{exc} | sql={sql}")
                raise
            finally:
                if conn is not None:
                    self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager that runs a block atomically and yields a connection.

        The transaction is committed on normal exit and rolled back on any exception.
        """
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    _rollback(conn)
                    raise
            except sqlite3.Error as exc:
                log_error("transaction", str(exc))
                raise
            finally:
                self._release(conn)

    @staticmethod
    def query_in(conn, sql, params=()):
        """Run a SELECT on a transaction connection and return list of dicts."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    def scalar_in(self, conn, sql, params=(), default=0):
        rows = self.query_in(conn, sql, params)
        if not rows:
            return default
        value = list(rows[0].values())[0]
        return default if value is None else value

    @staticmethod
    def update_in(conn, sql, params=()):
        """Run an INSERT/UPDATE/DELETE on a transaction connection; return row count."""
        return conn.execute(sql, tuple(params)).rowcount

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            ensure_directories()
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except DB_ERRORS as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def table_structure(self, table):
        """Return the column metadata (PRAGMA table_info) for a table."""
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DatabaseManager()


def init_database(verbose=True):
    """Create missing tables, seed the default administrator and report status.

    Returns True when the database is usable, False otherwise.
    """
    if not ensure_directories():
        print("[DB] Cannot create the data/log directories.")
        return False
    if not db_manager.test_connection():
        print(f"[DB] Connection FAILED for database file: {db_manager.db_path}")
        return False
    try:
        conn = db_manager._open()
        try:
            conn.executescript(SCHEMA_SQL)
        finally:
            conn.close()

        created_admin = False
        with db_manager.transaction() as conn:
            if db_manager.scalar_in(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1") == 0:
                created_admin = db_manager.update_in(
                    conn,
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                ) > 0

        missing = [
            t for t in TABLE_NAMES
            if db_manager.scalar(
                "SELECT COUNT(*) AS c FROM sqlite_master WHERE type = 'table' AND name = ?", (t,)
            ) == 0
        ]
        if missing:
            print(f"[DB] Missing tables: {', '.join(missing)}")
            return False

        if verbose:
            print(f"[DB] Connected to SQLite database: {db_manager.db_path}")
            print(f"[DB] Tables accessible: {', '.join(TABLE_NAMES)}")
            for table in TABLE_NAMES:
                print(f"[DB] Structure of table '{table}':")
                for col in db_manager.table_structure(table):
                    pk = "PRIMARY KEY" if col.get("pk") else ""
                    print(f"       {str(col['name']):<14} {str(col['type']):<12} {pk}")
            if created_admin:
                print(f"[DB] Default administrator created: ID '{DEFAULT_ADMIN_ID}', "
                      f"password '{DEFAULT_ADMIN_PASSWORD}'. Change it after the first login.")
        log_system_event("DB_INIT", f"database={db_manager.db_path}")
        return True
    except DB_ERRORS as exc:
        print(f"[DB] Initialization failed: {exc}")
        log_error("init_database", str(exc))
        return False


try:
    init_database(verbose=False)
except Exception:
    pass
