"""SQLite connection pool, transaction handling and schema management."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


TABLE_NAMES = ("user", "book", "user_book")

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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseManager:
    """Pooled SQLite access with parameterised queries and explicit transactions."""

    def __init__(self, pool_size=DB_POOL_SIZE):
        self.db_path = FILE_PATHS["db_file"]
        self._pool_size = max(1, int(pool_size))
        self._idle = queue.Queue()
        self._open_count = 0
        self._count_lock = threading.Lock()
        self._write_lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False,
                                   isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the data directory and permissions.") from exc

    def _acquire(self):
        try:
            return self._idle.get_nowait()
        except queue.Empty:
            pass
        with self._count_lock:
            if self._open_count < self._pool_size:
                conn = self._connect()
                self._open_count += 1
                return conn
        try:
            return self._idle.get(timeout=15)
        except queue.Empty:
            raise DatabaseError("The database is busy. Please try again.")

    def _release(self, conn):
        self._idle.put(conn)

    def _close_conn(self, conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._count_lock:
            self._open_count = max(0, self._open_count - 1)

    def close_all(self):
        """Close all idle pooled connections (used before restores and at shutdown)."""
        while True:
            try:
                conn = self._idle.get_nowait()
            except queue.Empty:
                break
            self._close_conn(conn)

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError("A database query failed. See the system log for details.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE (auto-committed). Returns the affected row count."""
        conn = self._acquire()
        try:
            with self._write_lock:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError("A database update failed. See the system log for details.") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Open an IMMEDIATE transaction. Commits on success, rolls back on any exception."""
        conn = self._acquire()
        try:
            with self._write_lock:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except BaseException as exc:
                    self._rollback(conn)
                    if isinstance(exc, sqlite3.Error):
                        log_error("DB_TRANSACTION", str(exc))
                        raise DatabaseError("The operation could not be completed; no changes were saved.") from exc
                    raise
        finally:
            self._release(conn)

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @staticmethod
    def tx_query(conn, sql, params=()):
        """Run a SELECT inside an open transaction."""
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def tx_update(conn, sql, params=()):
        """Run an INSERT/UPDATE/DELETE inside an open transaction."""
        return conn.execute(sql, tuple(params)).rowcount

    # ----- diagnostics and schema ------------------------------------------
    def test_connection(self):
        """Open a fresh connection to db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_TEST", str(exc))
            return False

    def get_table_info(self, table_name):
        """Return column metadata for one of the PRD tables."""
        if table_name not in TABLE_NAMES:
            raise ValueError("Unknown table name")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def ensure_schema(self):
        """Create the PRD tables if missing and make sure a default administrator exists."""
        with self.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admins = self.tx_query(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
            if admins == 0:
                conn.execute(
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                log_system_event("DEFAULT_ADMIN", "default administrator account ensured")
        return True


db_manager = DatabaseManager()


def init_database():
    """Report connection status, make sure the schema exists and print table structures."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Database connection: FAILED (check the data directory and file permissions).")
        return False
    print("Database connection: OK")
    try:
        db_manager.ensure_schema()
    except DatabaseError as exc:
        print(f"Schema setup failed: {exc}")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.get_table_info(table)
        except DatabaseError as exc:
            print(f"Table '{table}': unavailable ({exc})")
            return False
        print(f"Table '{table}':")
        for column in columns:
            print(f"    {column['name']:<14} {column['type']:<14} pk={column['pk']}")
    return True


def _bootstrap_on_import():
    """Create tables on import so the database is ready for the services."""
    db_mode_manager.select_database_mode(prefer_sqlite=True)
    try:
        db_manager.ensure_schema()
    except Exception as exc:  # the import itself must never crash the program
        log_error("DB_INIT", str(exc))


_bootstrap_on_import()
