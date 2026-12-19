"""SQLite access layer: connection pool, transactions, schema creation and diagnostics."""
import contextlib
import functools
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import DATA_DIR, DB_FILE, DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."
TABLE_NAMES = ("user", "book", "user_book")

# NOTE: user_book uses a surrogate RecordId so that one user may hold up to two
# copies of the same book (duplicate-borrow rule) and keep reservation queue rows.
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def fetch_all_dicts(cursor):
    """Convert all rows of a cursor into plain dictionaries."""
    return [dict(row) for row in cursor.fetchall()]


def db_safe(failure_factory):
    """Decorator: convert database errors into a failure value built by failure_factory()."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except (DatabaseError, sqlite3.Error) as exc:
                log_error(func.__qualname__, str(exc))
                return failure_factory()
        return wrapper
    return decorator


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool and transactions."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.RLock()

    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            return self._connect()

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @staticmethod
    def _rollback(conn):
        try:
            conn.rollback()
        except sqlite3.Error:
            pass

    def close_all(self):
        """Close every pooled connection (used before replacing the database file)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return rows as a list of dictionaries."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return fetch_all_dicts(cursor)
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            raise DatabaseError(DB_ERROR_MESSAGE) from exc
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement in its own committed transaction."""
        conn = self._acquire()
        with self._lock:
            try:
                cursor = conn.execute(sql, tuple(params))
                conn.commit()
                return cursor.rowcount
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("execute_update", f"{exc} | SQL: {sql}")
                raise DatabaseError(DB_ERROR_MESSAGE) from exc
            finally:
                self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Yield a cursor inside an exclusive transaction; commit on success, roll back on error."""
        conn = self._acquire()
        with self._lock:
            try:
                conn.execute("BEGIN IMMEDIATE")
                cursor = conn.cursor()
                yield cursor
                conn.commit()
            except sqlite3.Error as exc:
                self._rollback(conn)
                log_error("transaction", str(exc))
                raise DatabaseError(DB_ERROR_MESSAGE) from exc
            except BaseException:
                self._rollback(conn)
                raise
            finally:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False


def ensure_tables():
    """Create the user, book and user_book tables if missing and ensure a default administrator."""
    with db_manager.transaction() as cur:
        for statement in SCHEMA_STATEMENTS:
            cur.execute(statement)
        cur.execute("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        if cur.fetchone()["cnt"] == 0:
            cur.execute(
                "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, 1)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("DEFAULT_ADMIN_CREATED", f"student_id={DEFAULT_ADMIN_ID}")
    return True


def init_database():
    """Report connection status, ensure tables exist and print table structures."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    print(f"Database mode : {mode}")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[ERROR] Cannot connect to the database. Check the file path and permissions.")
        return False
    try:
        ensure_tables()
        for table in TABLE_NAMES:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
            print(f"Table '{table}' ({count} row(s)):")
            for col in columns:
                pk_flag = " PRIMARY KEY" if col["pk"] else ""
                print(f"   - {col['name']:<14} {col['type'] or '':<14}{pk_flag}")
    except DatabaseError as exc:
        print(f"[ERROR] {exc}")
        return False
    print("[OK] Database connection established and tables are ready.")
    log_system_event("DATABASE_INITIALIZED", db_manager.db_path)
    return True


os.makedirs(DATA_DIR, exist_ok=True)
db_manager = DatabaseManager(DB_FILE)

try:
    ensure_tables()
except (DatabaseError, sqlite3.Error):
    # The failure has already been logged; init_database() reports it to the user at startup.
    pass
