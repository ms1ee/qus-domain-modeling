"""SQLite database access: connection pool, query helpers, transactions and schema."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_SETTINGS, FILE_PATHS, ensure_directories
from utils.logger import log_error, log_system_event

PRD_TABLES = ("user", "book", "user_book")
DEFAULT_ADMIN_ID = "admin"
DEFAULT_ADMIN_PASSWORD = "admin123"

SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS user (
        StudentId TEXT PRIMARY KEY,
        Name TEXT NOT NULL,
        Password TEXT NOT NULL,
        IsAdmin INTEGER DEFAULT 0,
        tel TEXT,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS book (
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
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL REFERENCES user(StudentId),
        BookId TEXT NOT NULL REFERENCES book(BookId),
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId, BookingState)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


class DatabaseManager:
    """Thread-safe SQLite connection pool with query helpers and transactions."""

    def __init__(self):
        self.db_path = FILE_PATHS["database_file"]
        self._pool = queue.Queue()
        self._pool_size = DB_SETTINGS["pool_size"]
        self._timeout = DB_SETTINGS["timeout"]
        self._created = 0
        self._lock = threading.Lock()

    # ----- pool management -------------------------------------------------
    def configure(self, db_path):
        """Change the database file. Existing pooled connections are closed."""
        with self._lock:
            self._close_pool_locked()
            self.db_path = db_path

    def _close_pool_locked(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            with contextlib.suppress(sqlite3.Error):
                conn.close()
        self._created = 0

    def close_all(self):
        """Close every pooled connection (called at shutdown)."""
        with self._lock:
            self._close_pool_locked()

    def _new_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=self._timeout,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            can_create = self._created < self._pool_size
            if can_create:
                self._created += 1
        if can_create:
            try:
                return self._new_connection()
            except (sqlite3.Error, OSError) as exc:
                with self._lock:
                    self._created -= 1
                log_error("db_connect", str(exc))
                raise DatabaseError("Unable to connect to the database.") from exc
        try:
            return self._pool.get(timeout=self._timeout)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again.") from exc

    def _release(self, conn):
        self._pool.put(conn)

    # ----- query helpers ---------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("db_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database query failed.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE/DDL statement. Returns the affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("db_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database update failed.") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager running the enclosed block inside BEGIN IMMEDIATE ... COMMIT.

        Any exception rolls the transaction back and is propagated.
        """
        conn = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        except sqlite3.Error as exc:
            log_error("db_transaction", str(exc))
            raise DatabaseError("A database transaction failed.") from exc
        finally:
            self._release(conn)

    @staticmethod
    def tx_fetch(conn, sql, params=()):
        """Run a SELECT inside an open transaction."""
        try:
            return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            raise DatabaseError("A database query failed.") from exc

    @staticmethod
    def tx_execute(conn, sql, params=()):
        """Run a write statement inside an open transaction. Returns the row count."""
        try:
            return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            raise DatabaseError("A database update failed.") from exc

    # ----- diagnostics and schema -----------------------------------------
    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=self._timeout)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("db_test_connection", str(exc))
            return False

    def create_tables(self):
        """Create the PRD tables (user, book, user_book) if they are missing."""
        for statement in SCHEMA_STATEMENTS:
            self.execute_update(statement)

    def get_table_structure(self, table_name):
        """Return the column description of one of the PRD tables."""
        if table_name not in PRD_TABLES:
            raise ValueError("Unknown table name.")
        return self.execute_query(f"PRAGMA table_info({table_name})")

    def table_count(self, table_name):
        """Return the number of rows in one of the PRD tables."""
        if table_name not in PRD_TABLES:
            raise ValueError("Unknown table name.")
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table_name}")
        return int(rows[0]["c"]) if rows else 0


db_manager = DatabaseManager()


def _ensure_default_admin():
    """Create a default administrator account when no administrator exists."""
    from utils.encrypt import encryptor

    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and int(rows[0]["c"]) > 0:
        return False
    db_manager.execute_update(
        "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
        (DEFAULT_ADMIN_ID, "System Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
    )
    db_manager.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
    log_system_event("default_admin", f"default administrator account '{DEFAULT_ADMIN_ID}' ensured")
    return True


def init_database():
    """Create tables, ensure a default administrator exists and check the connection.

    Returns True when the database is usable.
    """
    try:
        ensure_directories()
        db_manager.create_tables()
        _ensure_default_admin()
    except (DatabaseError, OSError) as exc:
        log_error("init_database", str(exc))
        return False
    log_system_event("database_initialized", f"path={db_manager.db_path}")
    return db_manager.test_connection()


# Importing this module creates the PRD tables when they are missing.
try:
    ensure_directories()
    db_manager.create_tables()
except (DatabaseError, OSError) as _exc:  # pragma: no cover - reported at startup instead
    log_error("import_database", str(_exc))
