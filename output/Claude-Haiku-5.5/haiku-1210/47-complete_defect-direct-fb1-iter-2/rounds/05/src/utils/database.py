"""Database access layer: SQLite connection pool, transactions and schema setup."""
import contextlib
import functools
import queue
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    SQLITE_DB_PATH,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = [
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
        PublishTime DATE,
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId TEXT NOT NULL REFERENCES user(StudentId),
        BookId TEXT NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def _ensure_default_admin(conn):
    row = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()
    if row[0] == 0:
        conn.execute(
            "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        log_system_event("default_admin", f"Default administrator '{DEFAULT_ADMIN_ID}' created")
        return True
    return False


def _apply_schema(path):
    """Create the PRD tables at path. Raises sqlite3.Error on failure."""
    conn = sqlite3.connect(path, timeout=10)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_default_admin():
    """Create the default administrator if no administrator exists. Returns True when created."""
    try:
        conn = sqlite3.connect(db_manager.db_path, timeout=10)
    except sqlite3.Error as exc:
        log_error("ensure_default_admin", str(exc))
        return False
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        created = _ensure_default_admin(conn)
        conn.commit()
        return created
    except sqlite3.Error as exc:
        conn.rollback()
        log_error("ensure_default_admin", str(exc))
        return False
    finally:
        conn.close()


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=SQLITE_DB_PATH, pool_size=DB_POOL_SIZE):
        self._db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._pool_path = db_path

    @property
    def db_path(self):
        return self._db_path

    @db_path.setter
    def db_path(self, value):
        with self._pool_lock:
            self._drain_pool()
            self._db_path = value
            self._pool_path = value
        try:
            _apply_schema(value)
        except sqlite3.Error as exc:
            log_error("set_db_path", f"cannot prepare database {value}: {exc}")

    def _open(self):
        try:
            conn = sqlite3.connect(self._db_path, timeout=10, check_same_thread=False)
        except sqlite3.Error as exc:
            raise DatabaseError(f"cannot open database: {exc}") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        with self._pool_lock:
            if self._pool_path != self._db_path:
                self._drain_pool()
                self._pool_path = self._db_path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        return self._open()

    def _release(self, conn):
        try:
            if conn.in_transaction:
                conn.rollback()
        except sqlite3.Error:
            conn.close()
            return
        with self._pool_lock:
            if self._pool_path == self._db_path and not self._pool.full():
                self._pool.put_nowait(conn)
                return
        conn.close()

    def _drain_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def close_all(self):
        """Close every pooled connection."""
        with self._pool_lock:
            self._drain_pool()

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(str(exc)) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        with self._write_lock:
            conn = self._acquire()
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("execute_update", f"{exc} | SQL: {sql}")
                raise DatabaseError(str(exc)) from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an exclusive transaction."""
        with self._write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.commit()
            except sqlite3.Error as exc:
                conn.rollback()
                log_error("transaction", str(exc))
                raise DatabaseError(str(exc)) from exc
            except Exception:
                conn.rollback()
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current database file and report success."""
        conn = None
        try:
            conn = sqlite3.connect(self._db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


def fetch_all(conn, sql, params=()):
    """Run a SELECT on an existing transaction connection and return dict rows."""
    return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]


def renumber_queue(conn, book_id):
    """Renumber reservation queue positions of a book and sync NumBookinged."""
    rows = conn.execute(
        "SELECT id FROM user_book WHERE BookId = ? AND BookingState > 0 ORDER BY BookingState, id",
        (book_id,),
    ).fetchall()
    for position, row in enumerate(rows, start=1):
        conn.execute("UPDATE user_book SET BookingState = ? WHERE id = ?", (position, row["id"]))
    conn.execute("UPDATE book SET NumBookinged = ? WHERE BookId = ?", (len(rows), book_id))


def guarded(failure):
    """Decorator converting unexpected errors into a failure result.

    failure is a zero-argument callable producing the value returned on error.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except DatabaseError as exc:
                log_error(func.__name__, f"database error: {exc}")
            except Exception as exc:  # keep the program running
                log_error(func.__name__, f"unexpected error: {exc!r}")
            return failure()
        return wrapper
    return decorator


def _print_table_structures():
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"]
        except DatabaseError:
            print(f"  [ERROR] Cannot read table '{table}'.")
            continue
        print(f"  Table '{table}' ({count} row(s)):")
        for column in columns:
            flag = " PRIMARY KEY" if column["pk"] else ""
            print(f"      {column['name']:<14} {column['type'] or '':<12}{flag}")


def init_database(verbose=False):
    """Create the PRD tables if missing. Returns True when the database is reachable and initialised."""
    ensure_directories()
    if verbose:
        print("Checking database connection...")
    try:
        _apply_schema(db_manager.db_path)
    except sqlite3.Error as exc:
        log_error("init_database", str(exc))
        if verbose:
            print(f"[ERROR] Database initialisation failed: {exc}")
        return False

    connected = db_manager.test_connection()
    if verbose:
        if connected:
            print(f"[OK] Connected to SQLite database: {db_manager.db_path}")
            _print_table_structures()
        else:
            print("[ERROR] Database connection test failed.")
    log_system_event("database_init", f"Initialised database; connected={connected}")
    return connected


db_manager = DatabaseManager(SQLITE_DB_PATH, DB_POOL_SIZE)
init_database(verbose=False)
