"""SQLite access layer: connection pool, parameterized queries and transactions."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_PATH, DB_TIMEOUT_SECONDS, POOL_SIZE
from utils.logger import log_error

TABLE_NAMES = ("user", "book", "user_book")


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show users."""


# NOTE: user_book uses a RecordId surrogate key so that a user can hold up to
# two copies of the same book (the PRD's composite key would forbid this).
# Foreign-key enforcement is disabled so that circulation records can be kept
# for borrowers identified by the student ID entered (no registration required).
SCHEMA_STATEMENTS = [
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
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
]


def fetch_dicts(conn, sql, params=()):
    """Run a query on an open connection and return the rows as dictionaries."""
    cursor = conn.execute(sql, tuple(params))
    columns = [column[0] for column in cursor.description] if cursor.description else []
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


class DatabaseManager:
    """Manages a pool of SQLite connections and provides safe query helpers."""

    def __init__(self, db_path=DB_PATH, pool_size=POOL_SIZE):
        self.db_path = db_path
        self._pool_size = pool_size
        self._pool = None
        self._pool_path = None
        self._pool_guard = threading.Lock()
        self._write_lock = threading.RLock()

    def _get_pool(self):
        with self._pool_guard:
            if self._pool is None or self._pool_path != self.db_path:
                self._pool = queue.Queue(maxsize=self._pool_size)
                self._pool_path = self.db_path
            return self._pool

    def _create_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
            check_same_thread=False,
            isolation_level=None,
        )
        conn.execute("PRAGMA foreign_keys = OFF")
        return conn

    def _checkout(self, pool):
        try:
            return pool.get_nowait()
        except queue.Empty:
            pass
        try:
            return self._create_connection()
        except (sqlite3.Error, OSError) as exc:
            self._report("connect", exc)
            raise DatabaseError("Unable to connect to the database. Please check the database configuration.") from exc

    @staticmethod
    def _checkin(pool, conn):
        try:
            pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    @staticmethod
    def _report(operation, exc):
        log_error(operation, f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _rollback(conn):
        try:
            conn.execute("ROLLBACK")
            return True
        except sqlite3.Error:
            return False

    def execute_query(self, sql, params=()):
        """Run a SELECT statement and return a list of dict rows."""
        pool = self._get_pool()
        conn = self._checkout(pool)
        try:
            rows = fetch_dicts(conn, sql, params)
        except sqlite3.Error as exc:
            conn.close()
            self._report("query", exc)
            raise DatabaseError("A database query failed. Please try again.") from exc
        except Exception:
            conn.close()
            raise
        self._checkin(pool, conn)
        return rows

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE statement and return the affected row count."""
        pool = self._get_pool()
        conn = self._checkout(pool)
        with self._write_lock:
            try:
                count = conn.execute(sql, tuple(params)).rowcount
            except sqlite3.Error as exc:
                conn.close()
                self._report("update", exc)
                raise DatabaseError("A database update failed. Please try again.") from exc
            except Exception:
                conn.close()
                raise
        self._checkin(pool, conn)
        return count

    @contextmanager
    def transaction(self):
        """Yield a connection inside an IMMEDIATE transaction (commit on success, rollback on error)."""
        pool = self._get_pool()
        conn = self._checkout(pool)
        healthy = True
        try:
            with self._write_lock:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                    yield conn
                    conn.execute("COMMIT")
                except BaseException as exc:
                    healthy = self._rollback(conn)
                    if isinstance(exc, sqlite3.Error):
                        self._report("transaction", exc)
                        raise DatabaseError("The operation could not be completed and was rolled back.") from exc
                    raise
        finally:
            if healthy:
                self._checkin(pool, conn)
            else:
                conn.close()

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
            return True
        except (sqlite3.Error, OSError) as exc:
            self._report("test_connection", exc)
            return False

    def close_all(self):
        """Close all pooled connections (used before restoring a backup and at exit)."""
        with self._pool_guard:
            pool = self._pool
            self._pool = None
        if pool is None:
            return
        while True:
            try:
                conn = pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass


db_manager = DatabaseManager()


def _ensure_schema():
    with db_manager.transaction() as conn:
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)


try:
    _ensure_schema()
except Exception as _exc:  # keep the program alive; errors are reported in init_database()
    log_error("init_schema", str(_exc))
    print(f"Warning: could not prepare database tables: {_exc}")


def init_database():
    """Report connection status, ensure the tables exist and print their structure."""
    print("=== Database initialization ===")
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection status: FAILED - the database file cannot be opened.")
        return False
    print("Connection status: OK")
    try:
        _ensure_schema()
    except DatabaseError as exc:
        print(f"Schema creation failed: {exc}")
        return False
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")[0]["cnt"]
        except DatabaseError as exc:
            print(f"Cannot access table '{table}': {exc}")
            return False
        print(f"Table '{table}' accessible ({count} rows). Structure:")
        for column in columns:
            key = "PK" if column["pk"] else ""
            print(f"    {column['name']:<14} {str(column['type']):<14} {key}")
    print("Database initialized successfully.")
    return True
