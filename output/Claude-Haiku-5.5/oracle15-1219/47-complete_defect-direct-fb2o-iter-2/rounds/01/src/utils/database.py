"""SQLite data access layer: connection pool, transactions, schema creation and status report."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import DB_FILE, DB_POOL_SIZE, DB_TIMEOUT_SECONDS
from utils.logger import log_error, log_system_event

TABLES = ("user", "book", "user_book")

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
    """CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId CHAR(20) NOT NULL REFERENCES user(StudentId),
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
]


class Transaction:
    """Thin wrapper around a connection used inside a transaction. Errors propagate."""

    def __init__(self, conn):
        self._conn = conn

    def query(self, sql, params=()):
        cursor = self._conn.execute(sql, tuple(params))
        return [dict(row) for row in cursor.fetchall()]

    def update(self, sql, params=()):
        return self._conn.execute(sql, tuple(params)).rowcount


class DatabaseManager:
    def __init__(self, db_path=DB_FILE, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self._pool = queue.Queue(maxsize=pool_size)
        self._lock = threading.RLock()
        self._created = 0

    # ----- pool management -------------------------------------------------
    def configure(self, db_path):
        """Switch to another database file and reset the connection pool."""
        with self._lock:
            self.close_all()
            self.db_path = db_path
            self._pool = queue.Queue(maxsize=self.pool_size)

    def _new_connection(self):
        directory = os.path.dirname(os.path.abspath(self.db_path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT_SECONDS,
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
        create = False
        with self._lock:
            if self._created < self.pool_size:
                self._created += 1
                create = True
        if create:
            try:
                return self._new_connection()
            except Exception:
                with self._lock:
                    self._created -= 1
                raise
        try:
            return self._pool.get(timeout=DB_TIMEOUT_SECONDS)
        except queue.Empty:
            raise sqlite3.OperationalError("Connection pool exhausted. Please try again later.")

    def _release(self, conn):
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            finally:
                with self._lock:
                    self._created -= 1

    def close_all(self):
        """Close all pooled connections (used on shutdown and before restores)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
            with self._lock:
                self._created -= 1

    @contextmanager
    def connection(self):
        conn = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn)

    @contextmanager
    def transaction(self):
        """Run a block inside a single atomic transaction (BEGIN IMMEDIATE ... COMMIT)."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
                yield Transaction(conn)
                conn.execute("COMMIT")
            except BaseException as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                if isinstance(exc, sqlite3.Error):
                    log_error("transaction", str(exc))
                raise

    # ----- public helpers --------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts. Returns [] on database errors."""
        try:
            with self.connection() as conn:
                return Transaction(conn).query(sql, params)
        except (sqlite3.Error, OSError) as exc:
            log_error("query", f"{exc}")
            return []

    def execute_update(self, sql, params=()):
        """Run a write statement inside a transaction and return the affected row count.

        Database errors are logged and re-raised so that callers can report them.
        """
        with self.transaction() as tx:
            return tx.update(sql, params)

    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()


db_manager = DatabaseManager()


def init_database():
    """Create the user, book and user_book tables (and indexes) if they are missing."""
    try:
        with db_manager.transaction() as tx:
            for statement in SCHEMA_STATEMENTS:
                tx.update(statement)
        log_system_event("database_init", f"schema ready at {db_manager.db_path}")
        return True
    except Exception as exc:
        log_error("database_init", str(exc))
        print("Database initialization failed. Check the log file for details.")
        return False


def get_table_structure(table_name):
    """Return the column description rows for one of the known tables."""
    if table_name not in TABLES:
        return []
    return db_manager.execute_query(f"PRAGMA table_info({table_name})")


def report_database_status():
    """Print connection status, table accessibility and table structures. Returns True if healthy."""
    print("Database mode : SQLite")
    print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        print("Connection    : FAILED - the database is unavailable. Some functions will not work.")
        return False
    print("Connection    : OK")
    healthy = True
    for table in TABLES:
        columns = get_table_structure(table)
        if not columns:
            print(f"Table '{table}': MISSING or not accessible")
            healthy = False
            continue
        rows = db_manager.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        count = rows[0]["c"] if rows else 0
        print(f"Table '{table}' ({len(columns)} columns, {count} rows):")
        for col in columns:
            key = " PK" if col["pk"] else ""
            print(f"    {col['name']:<14} {str(col['type']):<14}{key}")
    return healthy
