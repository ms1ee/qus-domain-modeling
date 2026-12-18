"""SQLite database access layer with connection pooling, transactions and schema setup."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.database import DB_TIMEOUT_SECONDS, POOL_SIZE, SQLITE_DB_PATH
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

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

CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState);
CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState);
"""


class DatabaseError(Exception):
    """Raised when a database operation fails in a recoverable way."""


def _ensure_schema(db_path):
    """Create the PRD tables if missing and seed the default administrator.

    Returns True if the default administrator was created. Raises OSError or sqlite3.Error on failure.
    """
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=DB_TIMEOUT_SECONDS)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA_SQL)
        seeded = False
        admin_count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
        if admin_count == 0:
            conn.execute(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            seeded = True
        conn.commit()
        return seeded
    finally:
        conn.close()


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/update/transaction helpers.

    The pool follows the current value of db_path: if db_path is changed, the schema is
    ensured on the new file, idle connections are closed and new connections are opened.
    """

    def __init__(self, db_path, pool_size=POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._pool = queue.Queue()
        self._open_count = 0
        self._lock = threading.RLock()
        self._pool_path = db_path
        self._conn_paths = {}

    def _connect(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,  # explicit transaction control
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        self._conn_paths[id(conn)] = self.db_path
        return conn

    def _discard(self, conn):
        with self._lock:
            self._conn_paths.pop(id(conn), None)
            self._open_count -= 1
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def _refresh_pool_locked(self):
        """Handle a changed db_path: ensure its schema and drop idle connections for the old file."""
        if self._pool_path == self.db_path:
            return
        self._pool_path = self.db_path
        try:
            _ensure_schema(self.db_path)
        except (OSError, sqlite3.Error) as exc:
            log_error("DB_SCHEMA", str(exc))
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._discard(conn)

    def _acquire(self):
        with self._lock:
            self._refresh_pool_locked()
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._lock:
            if self._open_count < self.pool_size:
                try:
                    conn = self._connect()
                except sqlite3.Error as exc:
                    log_error("DB_CONNECT", str(exc))
                    raise DatabaseError(
                        "Unable to connect to the database. Please check the database file and its permissions."
                    ) from exc
                self._open_count += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty as exc:
            raise DatabaseError("The database is busy. Please try again later.") from exc

    def _release(self, conn):
        if conn is None:
            return
        with self._lock:
            stale = self._conn_paths.get(id(conn)) != self.db_path
        if stale:
            self._discard(conn)
        else:
            self._pool.put(conn)

    def close_all(self):
        """Close all idle pooled connections (used at shutdown)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._discard(conn)

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(row) for row in rows]
        except (sqlite3.Error, ValueError, TypeError) as exc:
            log_error("DB_QUERY", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode and return the row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, ValueError, TypeError) as exc:
            log_error("DB_UPDATE", f"{exc} | SQL: {sql}")
            raise DatabaseError("A database error occurred while saving data.") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside a write transaction (BEGIN IMMEDIATE).

        Commits on success; rolls back on any exception, which is re-raised.
        """
        conn = self._acquire()
        try:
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
        except sqlite3.Error as exc:
            log_error("DB_TRANSACTION", str(exc))
            raise DatabaseError("The operation failed and no changes were saved.") from exc
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("DB_TEST", str(exc))
            return False


db_manager = DatabaseManager(SQLITE_DB_PATH)


def describe_tables():
    """Return {table_name: [column info dicts]} for the PRD tables."""
    return {
        table: db_manager.execute_query(f"PRAGMA table_info({table})")
        for table in TABLE_NAMES
    }


def init_database(verbose=True):
    """Create the PRD tables if missing, seed the default administrator and report status.

    Returns True on success, False if the database could not be initialized.
    """
    db_path = db_manager.db_path
    try:
        seeded = _ensure_schema(db_path)
    except (OSError, sqlite3.Error) as exc:
        log_error("DB_INIT", str(exc))
        if verbose:
            print("[ERROR] Database initialization failed. Check the data directory and file permissions.")
        return False

    if verbose:
        try:
            connected = db_manager.test_connection()
            print(f"[DB] SQLite database: {db_path}")
            print(f"[DB] Connection status: {'OK' if connected else 'FAILED'}")
            if seeded:
                print(f"[INFO] Default administrator created (ID: '{DEFAULT_ADMIN_ID}'). Change its password after first login.")
            for table, columns in describe_tables().items():
                print(f"[DB] Table '{table}' is accessible. Columns:")
                for col in columns:
                    flag = " PRIMARY KEY" if col.get("pk") else ""
                    print(f"       - {col['name']} {col['type'] or ''}{flag}")
        except DatabaseError as exc:
            print(f"[ERROR] {exc}")
            return False

    log_system_event("DB_INIT", f"Database initialized at {db_path}")
    return True


# Creating the PRD tables when this module is imported.
init_database(verbose=False)
