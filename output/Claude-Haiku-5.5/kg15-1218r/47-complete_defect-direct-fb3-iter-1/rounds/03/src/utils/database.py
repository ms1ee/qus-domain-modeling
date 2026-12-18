"""SQLite access layer: connection pool, transactions, schema creation and helpers."""
import functools
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DATABASE_PATH, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """A database operation failed. The message is safe to show to users."""


class BusinessRuleError(Exception):
    """A business rule was violated inside a database operation (rolls back)."""


def safe_operation(failure_message):
    """Decorator converting BusinessRuleError / DatabaseError into (False, message)."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except BusinessRuleError as exc:
                return False, str(exc)
            except DatabaseError:
                return False, failure_message
        return wrapper
    return decorator


def _dict_factory(cursor, row):
    return {column[0]: row[index] for index, column in enumerate(cursor.description)}


SCHEMA_STATEMENTS = [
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    # BorrowState: 0 = returned / reservation, 1 = borrowed.
    # BookingState: 0 = not reserved, >0 = reservation queue position.
    # An id column is added as primary key (SQLite has no BIT(1)/implicit PK here).
    """CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId) ON DELETE CASCADE,
        BookId CHAR(30) NOT NULL REFERENCES book(BookId) ON DELETE CASCADE,
        BorrowTime TEXT NOT NULL,
        ReturnTime TEXT,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseManager:
    """Thread-safe SQLite connection pool with query, update and transaction helpers."""

    def __init__(self, db_path, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._lock = threading.RLock()
        self._pool = queue.Queue(maxsize=pool_size)
        self._pool_path = None
        self._schema_paths = set()

    def _open_connection(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        try:
            conn.row_factory = _dict_factory
            conn.execute("PRAGMA foreign_keys = ON")
            # Make sure the PRD tables exist for every database file used.
            if path not in self._schema_paths:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                self._schema_paths.add(path)
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def _drain_pool(self):
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                return
            try:
                conn.close()
            except sqlite3.Error:
                pass

    def _acquire(self):
        with self._lock:
            path = self.db_path
            if self._pool_path != path:
                self._drain_pool()
                self._pool = queue.Queue(maxsize=self.pool_size)
                self._pool_path = path
            try:
                return self._pool.get_nowait(), path
            except queue.Empty:
                pass
        try:
            return self._open_connection(path), path
        except (sqlite3.Error, OSError) as exc:
            log_error("database connection", f"Cannot open '{path}': {exc}")
            raise DatabaseError(
                "Unable to connect to the database. Please check the configuration.") from exc

    def _release(self, conn, path):
        with self._lock:
            if path == self._pool_path and not self._pool.full():
                self._pool.put_nowait(conn)
                return
        try:
            conn.close()
        except sqlite3.Error:
            pass

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dicts keyed by column name."""
        conn, path = self._acquire()
        try:
            return conn.execute(sql, tuple(params)).fetchall()
        except sqlite3.Error as exc:
            log_error("database query", f"{exc} | SQL: {sql}")
            raise DatabaseError("Database query failed.") from exc
        finally:
            self._release(conn, path)

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement (auto-committed). Returns the affected row count."""
        conn, path = self._acquire()
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("database update", f"{exc} | SQL: {sql}")
            raise DatabaseError("Database update failed.") from exc
        finally:
            self._release(conn, path)

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction; commits or rolls back."""
        conn, path = self._acquire()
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
            log_error("database transaction", str(exc))
            raise DatabaseError("Database transaction failed; changes were rolled back.") from exc
        finally:
            self._release(conn, path)

    def test_connection(self):
        """Open a new connection to the current db_path and check it responds."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection test", f"Cannot connect to '{self.db_path}': {exc}")
            return False

    def close_all(self):
        """Close all pooled connections. Connections in use are closed when released."""
        with self._lock:
            self._drain_pool()
            self._pool_path = None


db_manager = DatabaseManager(DATABASE_PATH)


def print_table_structure():
    """Print the column structure of the PRD tables."""
    for table in TABLE_NAMES:
        print(f"\nTable: {table}")
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
        except DatabaseError:
            print("  (structure unavailable)")
            continue
        for column in columns:
            flags = []
            if column["pk"]:
                flags.append("PRIMARY KEY")
            if column["notnull"]:
                flags.append("NOT NULL")
            print(f"  {column['name']:<14} {str(column['type']):<14} {' '.join(flags)}")
    print()


def init_database(verbose=True):
    """Create the PRD tables if missing and verify they are accessible. Returns True on success."""
    if verbose:
        print(f"Checking database connection: {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("[ERROR] Cannot connect to the database. Check the file path and permissions.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        rows = db_manager.execute_query("SELECT name FROM sqlite_master WHERE type = 'table'")
        tables = {row["name"] for row in rows}
    except DatabaseError:
        if verbose:
            print("[ERROR] Database initialization failed. See logs/system.log for details.")
        return False
    missing = [name for name in TABLE_NAMES if name not in tables]
    if missing:
        if verbose:
            print(f"[ERROR] Missing tables: {', '.join(missing)}")
        return False
    log_system_event("database init", f"tables verified in {db_manager.db_path}")
    if verbose:
        print("[OK] Database connection established. Tables user, book and user_book are accessible.")
        print_table_structure()
    return True


# Create the schema silently when this module is imported.
init_database(verbose=False)
