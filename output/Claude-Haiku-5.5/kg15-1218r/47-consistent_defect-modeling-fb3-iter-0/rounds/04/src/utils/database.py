"""SQLite database access: connection pooling, transactions and schema setup."""
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
]


class DatabaseError(Exception):
    """Raised for database failures with a user-friendly message."""


class DatabaseManager:
    def __init__(self, db_path, pool_size=POOL_SIZE):
        self.db_path = db_path
        self._pool_size = max(1, int(pool_size))
        self._pool = queue.Queue(maxsize=self._pool_size)
        self._pool_path = None
        self._lock = threading.RLock()

    # ----- connection pool -------------------------------------------------
    def _connect(self, path):
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _drain_pool(self):
        while True:
            try:
                self._pool.get_nowait().close()
            except queue.Empty:
                break

    def _acquire(self, path):
        with self._lock:
            if self._pool_path != path:
                self._drain_pool()
                self._pool_path = path
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
        return self._connect(path)

    def _release(self, conn, path):
        with self._lock:
            if path == self._pool_path and not self._pool.full():
                if conn.in_transaction:
                    self._rollback(conn)
                self._pool.put_nowait(conn)
                return
        conn.close()

    def reset_pool(self):
        """Close all pooled connections (used before restoring a backup)."""
        with self._lock:
            self._drain_pool()
            self._pool_path = None

    @contextmanager
    def connection(self):
        """Borrow a pooled connection for the duration of the with-block."""
        path = self.db_path
        try:
            conn = self._acquire(path)
        except sqlite3.Error as exc:
            log_error("database_connection", str(exc))
            raise DatabaseError(
                "Unable to connect to the database. Please check the database file."
            ) from exc
        try:
            yield conn
        finally:
            self._release(conn, path)

    def _rollback(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error as exc:
            log_error("rollback", str(exc))

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT with rollback on error."""
        with self.connection() as conn:
            try:
                conn.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as exc:
                log_error("transaction_begin", str(exc))
                raise DatabaseError("The database is busy. Please try again.") from exc
            try:
                yield conn
            except BaseException:
                self._rollback(conn)
                raise
            else:
                try:
                    conn.execute("COMMIT")
                except sqlite3.Error as exc:
                    self._rollback(conn)
                    log_error("transaction_commit", str(exc))
                    raise DatabaseError("Changes could not be saved. Please try again.") from exc

    # ----- statement helpers ----------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("execute_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc

    def execute_update(self, sql, params=()):
        """Run a single INSERT/UPDATE/DELETE statement and return the row count."""
        try:
            with self.connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("execute_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while saving data.") from exc

    def tx_query(self, conn, sql, params=()):
        """Run a SELECT on a connection that is inside a transaction."""
        try:
            return [dict(row) for row in conn.execute(sql, tuple(params)).fetchall()]
        except sqlite3.Error as exc:
            log_error("tx_query", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while reading data.") from exc

    def tx_update(self, conn, sql, params=()):
        """Run a write statement on a connection that is inside a transaction."""
        try:
            return conn.execute(sql, tuple(params)).rowcount
        except sqlite3.Error as exc:
            log_error("tx_update", f"{exc} | sql={sql}")
            raise DatabaseError("A database error occurred while saving data.") from exc

    # ----- diagnostics and schema -----------------------------------------
    def test_connection(self):
        """Open a new connection to db_path and return True if it works."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=5)
            conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def create_schema(self):
        """Create the user, book and user_book tables if they are missing."""
        try:
            with self.transaction() as conn:
                for statement in SCHEMA_STATEMENTS:
                    conn.execute(statement)
        except sqlite3.Error as exc:
            log_error("create_schema", str(exc))
            raise DatabaseError("Could not create the database tables.") from exc

    def _ensure_default_admin(self):
        rows = self.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,))
        if not rows:
            self.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
            )

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for all PRD tables."""
        return {table: self.execute_query(f"PRAGMA table_info({table})") for table in TABLE_NAMES}

    def initialize(self, verbose=True):
        """Check connectivity, create tables, ensure the default admin and report status."""
        ensure_directories()

        def report(text):
            if verbose:
                print(text)

        if not self.test_connection():
            report(f"[error] Cannot connect to the SQLite database at {self.db_path}")
            return False
        report(f"[ok] Connected to SQLite database: {self.db_path}")
        try:
            self.create_schema()
            self._ensure_default_admin()
            structure = self.describe_tables()
            counts = {t: self.execute_query(f'SELECT COUNT(*) AS cnt FROM "{t}"')[0]["cnt"]
                      for t in TABLE_NAMES}
        except DatabaseError as exc:
            report(f"[error] Database initialization failed: {exc}")
            return False
        if verbose:
            for table in TABLE_NAMES:
                columns = ", ".join(f"{c['name']} {c['type']}" for c in structure[table])
                report(f"[ok] Table '{table}' ({counts[table]} rows): {columns}")
        log_system_event("database_init", f"Database ready at {self.db_path}")
        return True


db_manager = DatabaseManager(FILE_PATHS["database"])


def init_database(verbose=True):
    """Create PRD tables if missing and report the database status."""
    return db_manager.initialize(verbose=verbose)


# Importing this module makes sure the tables exist (quietly).
try:
    init_database(verbose=False)
except Exception as _exc:  # keep the module importable even if the DB is unavailable
    print(f"[warning] Database initialization skipped: {_exc}")
