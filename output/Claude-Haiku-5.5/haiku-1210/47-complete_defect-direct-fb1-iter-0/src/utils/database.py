"""SQLite database access: connection pool, transactions and schema creation.

Tables follow the PRD: user, book and user_book (circulation records).
"""
import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import DB_POOL_SIZE, DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD, FILE_PATHS
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(20) PRIMARY KEY,
        Name VARCHAR(20) NOT NULL,
        Password VARCHAR(32) NOT NULL,
        IsAdmin INTEGER DEFAULT 0 CHECK (IsAdmin IN (0, 1)),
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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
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
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book(BookId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book(StudentId)",
)


class DatabaseError(Exception):
    """Raised when a transaction fails because of a database problem."""


class TransactionAbort(Exception):
    """Raised inside a transaction block to roll back and report a business-rule failure."""


class DatabaseManager:
    """Manages SQLite connections through a simple pool and serialises write transactions.

    Every pooled connection remembers the database file it was opened for. A connection is
    only reused while that file is still the current db_path, so changing db_path (by
    set_database_path or by direct assignment) never sends statements to the old file.
    """

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = None
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()

    @property
    def write_lock(self):
        return self._write_lock

    def set_database_path(self, db_path):
        with self._pool_lock:
            self._close_pool_locked()
            self.db_path = db_path
        self.create_tables()

    # ----- connection pool -------------------------------------------------
    def _get_pool(self):
        with self._pool_lock:
            if self._pool is None:
                self._pool = queue.Queue(maxsize=DB_POOL_SIZE)
            return self._pool

    def _close_pool_locked(self):
        if self._pool is None:
            return
        while True:
            try:
                _path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._pool = None

    def _connect(self, path):
        """Open a connection to `path`. Does not create directories; failures raise sqlite3.Error."""
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _acquire(self):
        """Return (conn, path) for the current database path."""
        path = self.db_path
        pool = self._get_pool()
        while True:
            try:
                pooled_path, conn = pool.get_nowait()
            except queue.Empty:
                break
            if pooled_path == path:
                return conn, path
            try:
                conn.close()
            except sqlite3.Error:
                pass
        return self._connect(path), path

    def _release(self, conn, path):
        if path != self.db_path:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            return
        pool = self._get_pool()
        try:
            pool.put_nowait((path, conn))
        except queue.Full:
            conn.close()

    # ----- statement helpers ----------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows (empty list on error)."""
        acquired = None
        try:
            acquired = self._acquire()
            conn, _path = acquired
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_query", f"{exc} | SQL: {sql}")
            return []
        finally:
            if acquired is not None:
                self._release(*acquired)

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE in autocommit mode; returns affected rows (0 on error)."""
        acquired = None
        try:
            acquired = self._acquire()
            conn, _path = acquired
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except (sqlite3.Error, OSError) as exc:
            log_error("execute_update", f"{exc} | SQL: {sql}")
            return 0
        finally:
            if acquired is not None:
                self._release(*acquired)

    @contextlib.contextmanager
    def transaction(self):
        """Atomic write transaction. Yields a connection; use query_tx/update_tx with it.

        Raising TransactionAbort inside the block rolls back and re-raises it.
        Database errors are rolled back and raised as DatabaseError.
        """
        with self._write_lock:
            acquired = None
            conn = None
            try:
                acquired = self._acquire()
                conn, _path = acquired
                conn.execute("BEGIN IMMEDIATE")
                yield conn
                conn.execute("COMMIT")
            except BaseException as exc:
                if conn is not None:
                    try:
                        if conn.in_transaction:
                            conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                if isinstance(exc, (sqlite3.Error, OSError)):
                    log_error("transaction", str(exc))
                    raise DatabaseError(str(exc)) from exc
                raise
            finally:
                if acquired is not None:
                    self._release(*acquired)

    @staticmethod
    def query_tx(conn, sql, params=()):
        return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]

    @staticmethod
    def update_tx(conn, sql, params=()):
        return conn.execute(sql, tuple(params)).rowcount

    # ----- setup and diagnostics ------------------------------------------
    def test_connection(self):
        """Open a new connection to the current database file and run a trivial query."""
        conn = None
        try:
            conn = self._connect(self.db_path)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_tables(self):
        """Create the parent directory (if needed) and the user, book and user_book tables."""
        with self._write_lock:
            conn = None
            try:
                directory = os.path.dirname(os.path.abspath(self.db_path))
                os.makedirs(directory, exist_ok=True)
                conn = self._connect(self.db_path)
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
                return True
            except (sqlite3.Error, OSError) as exc:
                log_error("create_tables", str(exc))
                return False
            finally:
                if conn is not None:
                    conn.close()

    def initialize(self):
        """Report connection status, verify table access and print table structures."""
        print("=" * 60)
        print("Database initialization")
        print(f"  Mode: SQLite | File: {self.db_path}")
        if not self.create_tables():
            print("  [ERROR] Cannot create or open the database. Check file permissions and the data directory.")
            return False
        if not self.test_connection():
            print("  [ERROR] Cannot connect to the database. Check file permissions and the data directory.")
            return False
        print("  [OK] Connection established.")
        for table in TABLE_NAMES:
            rows = self.execute_query(f"SELECT COUNT(*) AS cnt FROM {table}")
            if not rows:
                print(f"  [ERROR] Cannot access table '{table}'.")
                return False
            print(f"  [OK] Table '{table}' accessible ({rows[0]['cnt']} rows).")
            for column in self.execute_query(f"PRAGMA table_info({table})"):
                pk_flag = "PK" if column["pk"] else ""
                print(f"       - {column['name']:<14} {str(column['type']):<14} {pk_flag}")
        self._ensure_default_admin()
        print("=" * 60)
        log_system_event("DB_INIT", "Database initialized successfully")
        return True

    def _ensure_default_admin(self):
        if self.execute_query("SELECT StudentId FROM user WHERE IsAdmin = 1 LIMIT 1"):
            return
        existing = self.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if existing:
            self.execute_update("UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        else:
            self.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )
        print(f"  [INFO] Default administrator account: ID '{DEFAULT_ADMIN_ID}' "
              f"(initial password '{DEFAULT_ADMIN_PASSWORD}'). Change it after first login.")
        log_system_event("DB_INIT", "Default administrator account ensured")


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database():
    """Initialize the database: check connection, tables and print structure. Returns bool."""
    return db_manager.initialize()


# Importing this module creates the PRD tables when they are missing.
db_manager.create_tables()
