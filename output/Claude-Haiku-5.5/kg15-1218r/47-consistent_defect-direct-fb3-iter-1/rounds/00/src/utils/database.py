"""SQLite database access: connection pool, transactions, and schema creation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, FILE_PATHS
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user(StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book(BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0,
        BookingState INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


def tx_query(conn, sql, params=()):
    """Run a SELECT on an existing connection and return rows as dicts."""
    try:
        cursor = conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error as exc:
        log_error("query", f"{exc} | {sql}")
        raise DatabaseError("Database query failed.") from exc


def tx_update(conn, sql, params=()):
    """Run a DML statement on an existing connection and return the affected row count."""
    try:
        cursor = conn.execute(sql, tuple(params))
        return cursor.rowcount
    except sqlite3.Error as exc:
        log_error("update", f"{exc} | {sql}")
        raise DatabaseError("Database update failed.") from exc


def _rollback(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        return True
    except sqlite3.Error:
        return False


class DatabaseManager:
    """Manages a pool of SQLite connections and provides query/update/transaction helpers."""

    def __init__(self, db_path=None, pool_size=DB_POOL_SIZE):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self._pool = queue.Queue(maxsize=max(1, pool_size))
        self._pool_path = None
        self._lock = threading.Lock()

    # ----- connection pool -------------------------------------------------
    def _new_connection(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=10,
            check_same_thread=False,
            isolation_level=None,  # autocommit; explicit BEGIN in transaction()
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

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

    def _acquire(self):
        with self._lock:
            if self._pool_path != self.db_path:
                self._drain_pool()
                self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        try:
            return self._new_connection()
        except (sqlite3.Error, OSError) as exc:
            log_error("connect", str(exc))
            raise DatabaseError("Cannot connect to the database. Check the database file and permissions.") from exc

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            conn.close()

    def close_all(self):
        """Close all pooled connections."""
        self._drain_pool()

    # ----- public API ------------------------------------------------------
    def execute_query(self, sql, params=()):
        """Execute a SELECT with '?' placeholders and return a list of dict rows."""
        conn = self._acquire()
        try:
            return tx_query(conn, sql, params)
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Execute an INSERT/UPDATE/DELETE statement and return the affected row count."""
        conn = self._acquire()
        try:
            return tx_update(conn, sql, params)
        finally:
            self._release(conn)

    @contextlib.contextmanager
    def transaction(self):
        """Context manager yielding a connection inside BEGIN IMMEDIATE ... COMMIT/ROLLBACK."""
        conn = self._acquire()
        broken = False
        try:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if not _rollback(conn):
                    broken = True
                raise
        except sqlite3.Error as exc:
            log_error("transaction", str(exc))
            raise DatabaseError("Transaction failed; no changes were saved.") from exc
        finally:
            if broken:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            else:
                self._release(conn)

    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=5)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False


db_manager = DatabaseManager()


def create_schema(manager=None):
    """Create the user, book and user_book tables if they do not exist."""
    manager = manager or db_manager
    try:
        with manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
        log_system_event("schema", "tables verified")
        return True
    except DatabaseError:
        return False


def init_database(verbose=True):
    """Check the connection, create missing tables and optionally print table structures."""
    if verbose:
        print(f"[Database] SQLite file: {db_manager.db_path}")
    if not db_manager.test_connection():
        print("[Database] Connection FAILED. Check the database path and permissions.")
        return False
    if verbose:
        print("[Database] Connection OK.")
    if not create_schema(db_manager):
        print("[Database] Could not create the required tables.")
        return False

    all_ok = True
    for table in TABLE_NAMES:
        try:
            columns = db_manager.execute_query(f"PRAGMA table_info({table})")
            count = db_manager.execute_query(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"]
        except DatabaseError:
            all_ok = False
            print(f"[Database] Table '{table}' is not accessible.")
            continue
        if verbose:
            print(f"[Database] Table '{table}' ({count} rows):")
            for col in columns:
                pk = " PRIMARY KEY" if col["pk"] else ""
                print(f"    - {col['name']}: {col['type'] or 'UNKNOWN'}{pk}")
    if verbose and all_ok:
        print("[Database] All tables are accessible.")
    return all_ok


create_schema(db_manager)
