"""SQLite access layer: connection pool, transactions, schema creation and health checks."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.settings import (
    DB_PATH,
    DB_POOL_SIZE,
    DB_TIMEOUT_SECONDS,
    DEFAULT_ADMIN,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


DB_ERRORS = (DatabaseError, sqlite3.Error)
TABLE_NAMES = ("user", "book", "user_book")

# NumStorage is the current stock on the shelf; NumCanBorrow mirrors it (available copies).
# NumBookinged may exceed NumStorage: queued reservations are limited by total copies
# (NumStorage + copies on loan), which is enforced by the reservation service.
SCHEMA_STATEMENTS = (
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
        NumStorage INTEGER DEFAULT 0,
        NumCanBorrow INTEGER DEFAULT 0,
        NumBookinged INTEGER DEFAULT 0,
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        CHECK (NumStorage >= 0),
        CHECK (NumCanBorrow >= 0 AND NumCanBorrow <= NumStorage),
        CHECK (NumBookinged >= 0)
    )""",
    """CREATE TABLE IF NOT EXISTS user_book (
        StudentId TEXT NOT NULL,
        BookId TEXT NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER NOT NULL DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER NOT NULL DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (StudentId, BookId),
        FOREIGN KEY (StudentId) REFERENCES user (StudentId) ON DELETE CASCADE,
        FOREIGN KEY (BookId) REFERENCES book (BookId) ON DELETE CASCADE
    )""",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BookingState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_user ON user_book (StudentId, BorrowState)",
)


def _rollback_quietly(conn):
    try:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
    except sqlite3.Error:
        pass


class DatabaseManager:
    """Pooled SQLite access. Use transaction() for multi-step business operations.

    Inside a transaction block, use the yielded connection directly; do not call
    execute_update() from inside the block (it would wait on the open transaction).
    """

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = pool_size
        self.write_lock = threading.RLock()
        self._pools = {}
        self._pools_lock = threading.Lock()
        self._schema_ready = set()

    def _pool(self):
        with self._pools_lock:
            pool = self._pools.get(self.db_path)
            if pool is None:
                pool = queue.Queue(maxsize=self.pool_size)
                self._pools[self.db_path] = pool
            return pool

    def _ensure_schema(self, conn):
        """Create the PRD tables for the current path the first time it is used."""
        if self.db_path in self._schema_ready:
            return
        for statement in SCHEMA_STATEMENTS:
            conn.execute(statement)
        self._schema_ready.add(self.db_path)

    def _open_connection(self):
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(
                self.db_path,
                timeout=DB_TIMEOUT_SECONDS,
                check_same_thread=False,
                isolation_level=None,
            )
        except (OSError, sqlite3.Error) as exc:
            raise DatabaseError(f"Cannot open database '{self.db_path}': {exc}") from exc
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            self._ensure_schema(conn)
        except sqlite3.Error as exc:
            conn.close()
            raise DatabaseError(f"Cannot prepare database '{self.db_path}': {exc}") from exc
        return conn

    @contextmanager
    def get_connection(self):
        """Borrow a pooled connection and return it afterwards."""
        pool = self._pool()
        try:
            conn = pool.get_nowait()
        except queue.Empty:
            conn = self._open_connection()
        try:
            yield conn
        finally:
            _rollback_quietly(conn)
            try:
                pool.put_nowait(conn)
            except queue.Full:
                conn.close()

    @contextmanager
    def transaction(self):
        """Run a block inside BEGIN IMMEDIATE ... COMMIT with rollback on error."""
        with self.write_lock:
            try:
                with self.get_connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        yield conn
                        conn.execute("COMMIT")
                    except BaseException as exc:
                        _rollback_quietly(conn)
                        if isinstance(exc, sqlite3.Error):
                            raise DatabaseError(f"Transaction failed: {exc}") from exc
                        raise
            except DatabaseError:
                raise
            except (sqlite3.Error, OSError) as exc:
                log_error("transaction", str(exc))
                raise DatabaseError(f"Transaction failed: {exc}") from exc

    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dict rows."""
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(sql, tuple(params))
                return [dict(row) for row in cursor.fetchall()]
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("db_query", f"{exc} | sql={sql}")
            if isinstance(exc, DatabaseError):
                raise
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in autocommit mode and return the affected row count."""
        try:
            with self.write_lock:
                with self.get_connection() as conn:
                    cursor = conn.execute(sql, tuple(params))
                    return cursor.rowcount
        except (sqlite3.Error, OSError, DatabaseError) as exc:
            log_error("db_update", f"{exc} | sql={sql}")
            if isinstance(exc, DatabaseError):
                raise
            raise DatabaseError(f"Database update failed: {exc}") from exc

    def test_connection(self):
        """Open a brand-new connection to db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("test_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def describe_tables(self):
        """Return {table_name: [column info dicts]} for the PRD tables."""
        structure = {}
        for table in TABLE_NAMES:
            structure[table] = self.execute_query(f"PRAGMA table_info({table})")
        return structure

    def record_count(self, table):
        if table not in TABLE_NAMES:
            raise ValueError(f"Unknown table: {table}")
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return rows[0]["c"] if rows else 0


db_manager = DatabaseManager(DB_PATH)


def init_database():
    """Create the PRD tables if missing and seed a default administrator if no users exist."""
    try:
        ensure_directories()
        with db_manager.write_lock:
            with db_manager.get_connection() as conn:
                existing = conn.execute("SELECT COUNT(*) AS c FROM user").fetchone()["c"]
                if existing == 0:
                    conn.execute(
                        "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                        (
                            DEFAULT_ADMIN["student_id"],
                            DEFAULT_ADMIN["name"],
                            encryptor.md5_hash(DEFAULT_ADMIN["password"]),
                        ),
                    )
                    log_system_event("init_database", "default administrator account created")
        log_system_event("init_database", f"schema ready at {db_manager.db_path}")
        return True
    except (DatabaseError, sqlite3.Error, OSError) as exc:
        log_error("init_database", str(exc))
        return False


# Importing this module makes sure the tables exist.
init_database()
