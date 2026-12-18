"""SQLite access layer: connection pool, transactions, locking and schema creation."""
import contextlib
import os
import queue
import sqlite3
import threading

from config.database_mode import db_mode_manager
from config.settings import (
    DB_TIMEOUT,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_PASSWORD,
    FILE_PATHS,
    POOL_SIZE,
    ensure_directories,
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
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumCanBorrow <= NumStorage),
        CHECK (NumBookinged <= NumStorage)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS user_book (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(20) NOT NULL REFERENCES user (StudentId),
        BookId CHAR(30) NOT NULL REFERENCES book (BookId),
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId)",
)


class DatabaseError(Exception):
    """Raised when a database operation fails."""


def _apply_schema(conn):
    """Create tables and indexes, and the default administrator if none exists.

    Works on a raw sqlite3 connection. Returns True when the default admin was created.
    """
    for statement in SCHEMA_STATEMENTS:
        conn.execute(statement)
    count = conn.execute("SELECT COUNT(*) FROM user WHERE IsAdmin = 1").fetchone()[0]
    if count == 0:
        conn.execute(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
            (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
        )
        return True
    return False


class DBManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=None):
        self.db_path = db_path or FILE_PATHS["db_file"]
        self.mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
        self.write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=POOL_SIZE)
        self._pool_lock = threading.Lock()
        self._created = 0
        self._pool_path = self.db_path

    # ----- schema preparation ---------------------------------------------
    def _prepare_schema(self, path):
        """Make sure the given database file contains the PRD tables."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT, isolation_level=None)
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("BEGIN IMMEDIATE")
            try:
                _apply_schema(conn)
                conn.execute("COMMIT")
            except BaseException:
                try:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
        finally:
            conn.close()

    # ----- connection pool -------------------------------------------------
    def _connect(self):
        conn = sqlite3.connect(
            self.db_path,
            timeout=DB_TIMEOUT,
            check_same_thread=False,
            isolation_level=None,  # autocommit; transactions are managed explicitly
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        return conn

    def _acquire(self):
        if self._pool_path != self.db_path:
            self.reset_pool()
            try:
                self._prepare_schema(self.db_path)
            except (sqlite3.Error, OSError) as exc:
                log_error("DB_SCHEMA", str(exc))
                raise DatabaseError(f"Cannot prepare the database: {exc}") from exc
            self._pool_path = self.db_path
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            pass
        with self._pool_lock:
            if self._created < POOL_SIZE:
                try:
                    conn = self._connect()
                except sqlite3.Error as exc:
                    log_error("DB_CONNECT", str(exc))
                    raise DatabaseError(f"Cannot connect to the database: {exc}") from exc
                self._created += 1
                return conn
        try:
            return self._pool.get(timeout=DB_TIMEOUT)
        except queue.Empty as exc:
            raise DatabaseError("Timed out waiting for a free database connection.") from exc

    def _release(self, conn):
        if conn is None:
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            self._close(conn)

    def _close(self, conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass
        with self._pool_lock:
            self._created = max(0, self._created - 1)

    def reset_pool(self):
        """Close all idle pooled connections (used before restores and on shutdown)."""
        while True:
            try:
                conn = self._pool.get_nowait()
            except queue.Empty:
                break
            try:
                conn.close()
            except sqlite3.Error:
                pass
        with self._pool_lock:
            self._created = 0

    # ----- query helpers ---------------------------------------------------
    def query_on(self, conn, sql, params=()):
        """Run a SELECT on the given connection and return a list of dicts."""
        try:
            cursor = conn.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        except sqlite3.Error as exc:
            log_error("DB_QUERY", f"{exc} | SQL={sql}")
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def update_on(self, conn, sql, params=()):
        """Run an INSERT/UPDATE/DELETE on the given connection; returns affected rows."""
        try:
            cursor = conn.execute(sql, tuple(params))
            return cursor.rowcount
        except sqlite3.Error as exc:
            log_error("DB_UPDATE", f"{exc} | SQL={sql}")
            raise DatabaseError(f"Database update failed: {exc}") from exc

    def execute_query(self, sql, params=()):
        """Run a SELECT with parameters ("?" placeholders); returns list of dicts."""
        conn = None
        try:
            conn = self._acquire()
            return self.query_on(conn, sql, params)
        finally:
            self._release(conn)

    def execute_update(self, sql, params=()):
        """Run a write statement in autocommit mode; returns the affected row count."""
        with self.write_lock:
            conn = None
            try:
                conn = self._acquire()
                return self.update_on(conn, sql, params)
            finally:
                self._release(conn)

    def _rollback(self, conn):
        try:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def transaction(self):
        """Yield a connection inside BEGIN IMMEDIATE ... COMMIT (rollback on error).

        Use query_on()/update_on() with the yielded connection inside the block.
        """
        with self.write_lock:
            conn = self._acquire()
            try:
                conn.execute("BEGIN IMMEDIATE")
                try:
                    yield conn
                    conn.execute("COMMIT")
                except BaseException:
                    self._rollback(conn)
                    raise
            except sqlite3.Error as exc:
                log_error("DB_TRANSACTION", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc
            finally:
                self._release(conn)

    # ----- diagnostics -----------------------------------------------------
    def test_connection(self):
        """Open a new connection to the current db_path and run a trivial query."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT)
            try:
                conn.execute("SELECT 1").fetchone()
                return True
            finally:
                conn.close()
        except sqlite3.Error as exc:
            log_error("DB_TEST", str(exc))
            return False

    def table_structure(self, table):
        """Return PRAGMA table_info rows for one of the known tables."""
        if table not in TABLES:
            raise ValueError(f"Unknown table: {table}")
        return self.execute_query(f"PRAGMA table_info({table})")


db_manager = DBManager()


def init_database(verbose=True):
    """Create the schema if missing, create the default admin, and report status."""
    try:
        ensure_directories()
        if not db_manager.test_connection():
            if verbose:
                print(f"Database connection: FAILED ({db_manager.db_path})")
            return False
        if verbose:
            print(f"Database connection: OK (mode={db_manager.mode}, file={db_manager.db_path})")

        with db_manager.transaction() as conn:
            created = _apply_schema(conn)
        if created and verbose:
            print(f"Default administrator created: ID '{DEFAULT_ADMIN_ID}' (please change the password).")

        if verbose:
            for table in TABLES:
                print(f"\nTable '{table}' structure:")
                for column in db_manager.table_structure(table):
                    flags = []
                    if column["pk"]:
                        flags.append("PRIMARY KEY")
                    if column["notnull"]:
                        flags.append("NOT NULL")
                    print(f"  {column['name']:<14} {column['type']:<14} {' '.join(flags)}")
        log_system_event("DATABASE_INIT", f"Database ready at {db_manager.db_path}")
        return True
    except (DatabaseError, sqlite3.Error, OSError, ValueError) as exc:
        log_error("DB_INIT", str(exc))
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False


try:
    init_database(verbose=False)
except Exception:  # Importing this module must never crash the program.
    pass
