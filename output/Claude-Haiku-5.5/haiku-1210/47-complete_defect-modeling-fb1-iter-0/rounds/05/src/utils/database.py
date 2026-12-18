"""SQLite data access layer: connection pool, parameterised queries and transactions."""
import contextlib
import queue
import sqlite3
import threading

from config.settings import (
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
)

INDEX_STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState, BorrowState)",
)


class DatabaseError(Exception):
    """Raised when a write or transaction operation fails."""


def fetch_one(conn, sql, params=()):
    """Return the first row as a dict, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return dict(row) if row is not None else None


def fetch_scalar(conn, sql, params=()):
    """Return the first column of the first row, or None."""
    row = conn.execute(sql, tuple(params)).fetchone()
    return row[0] if row is not None else None


class DatabaseManager:
    """Manages a pool of SQLite connections and provides safe query helpers."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["database_file"]
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
        self._pool_path = None
        self._ready_paths = set()

    # ----- connection pool -------------------------------------------------
    def _new_connection(self):
        try:
            conn = sqlite3.connect(
                self.db_path,
                timeout=DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
        except sqlite3.Error as exc:
            log_error("DB_CONNECT", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _acquire(self):
        conn = None
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                conn = None
        if conn is None:
            conn = self._new_connection()
        if self.db_path not in self._ready_paths:
            try:
                self._create_schema(conn)
            except sqlite3.Error as exc:
                self._release(conn)
                log_error("DB_INIT", str(exc))
                raise DatabaseError(f"Cannot create tables: {exc}") from exc
            self._ready_paths.add(self.db_path)
        return conn

    def _release(self, conn):
        with self._lock:
            if self._pool_path == self.db_path and not self._pool.full():
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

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
        with self._lock:
            self._drain_pool()
            self._pool_path = None

    # ----- query helpers ----------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts. Errors are logged and yield []."""
        try:
            conn = self._acquire()
        except DatabaseError:
            return []
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", str(exc))
            return []
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns affected row count."""
        conn = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", str(exc))
            raise DatabaseError(f"Update failed: {exc}") from exc
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside an IMMEDIATE (write-locked) transaction."""
        conn = self._acquire()
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                raise DatabaseError(f"Cannot start transaction: {exc}") from exc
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
            raise DatabaseError(f"Transaction failed: {exc}") from exc
        finally:
            self._release(conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("DB_CONNECT_TEST", str(exc))
            return False

    # ----- schema -----------------------------------------------------------
    def _create_schema(self, conn):
        """Create the PRD tables and indexes on the given connection (no sample data)."""
        for statement in SCHEMA_STATEMENTS + INDEX_STATEMENTS:
            conn.execute(statement)

    def init_tables(self):
        """Create the PRD tables and indexes if they are missing."""
        self._ready_paths.discard(self.db_path)
        conn = self._acquire()
        self._release(conn)

    def get_table_structure(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        result = {}
        for table in TABLES:
            result[table] = self.execute_query(f"PRAGMA table_info({table})")
        return result


db_manager = DatabaseManager()


def ensure_default_admin():
    """Create the default administrator account if no administrator exists."""
    rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
    if rows and rows[0]["c"] == 0:
        exists = db_manager.execute_query(
            "SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
        )
        if not exists:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
            log_system_event("INIT", f"default administrator account '{DEFAULT_ADMIN_ID}' created")


def init_database():
    """Check the connection, create tables and print a status report. Returns True on success."""
    print("Checking database connection...")
    if not db_manager.test_connection():
        print(f"ERROR: cannot connect to the database at {db_manager.db_path}")
        return False
    try:
        db_manager.init_tables()
        ensure_default_admin()
        structure = db_manager.get_table_structure()
    except DatabaseError as exc:
        print(f"ERROR: database initialisation failed: {exc}")
        return False
    print(f"Database connection OK (SQLite: {db_manager.db_path})")
    for table, columns in structure.items():
        description = ", ".join(f"{col['name']} {col['type']}" for col in columns)
        print(f"  Table '{table}': {description}")
    return True


try:
    db_manager.init_tables()
except DatabaseError:
    pass
