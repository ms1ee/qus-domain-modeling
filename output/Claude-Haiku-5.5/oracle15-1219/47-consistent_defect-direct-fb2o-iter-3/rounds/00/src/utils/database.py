"""SQLite access layer: connection pool, parameterised queries and transactions."""

import contextlib
import os
import queue
import sqlite3
import threading

from config.settings import (
    DB_PATH,
    DB_POOL_SIZE,
    DEFAULT_ADMIN_ID,
    DEFAULT_ADMIN_NAME,
    DEFAULT_ADMIN_PASSWORD,
    ensure_directories,
)
from utils.encrypt import encryptor
from utils.logger import log_error, log_system_event

TABLE_NAMES = ("user", "book", "user_book")

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS user (
        StudentId VARCHAR(30) PRIMARY KEY,   -- Student ID
        Name VARCHAR(20) NOT NULL,           -- Name
        Password VARCHAR(32) NOT NULL,       -- Password (MD5 hash)
        IsAdmin INTEGER DEFAULT 0,           -- 0: regular user, 1: administrator
        tel VARCHAR(30),                     -- Contact information
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS book (
        BookName VARCHAR(30) NOT NULL,       -- Book title
        BookId CHAR(30) PRIMARY KEY,         -- Book ID
        Auth VARCHAR(20) NOT NULL,           -- Author
        Category VARCHAR(10),                -- Category
        Publisher VARCHAR(30),               -- Publisher
        PublishTime DATE,                    -- Publication date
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
        RecordId INTEGER PRIMARY KEY AUTOINCREMENT,
        StudentId VARCHAR(30) NOT NULL,
        BookId CHAR(30) NOT NULL,
        BorrowTime DATE NOT NULL,
        ReturnTime DATE,
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),   -- 0 returned/reservation, 1 borrowed
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),      -- reservation queue position
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (StudentId) REFERENCES user (StudentId),
        FOREIGN KEY (BookId) REFERENCES book (BookId)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState, BookingState)",
)


class DatabaseError(Exception):
    """Raised when a database operation cannot be completed."""


class DatabaseManager:
    """Thread-safe SQLite access with a small connection pool."""

    def __init__(self, db_path=DB_PATH, pool_size=DB_POOL_SIZE):
        self.db_path = db_path
        self.pool_size = max(1, int(pool_size))
        self._state_lock = threading.RLock()
        self._write_lock = threading.RLock()
        self._pool = queue.Queue(maxsize=self.pool_size)
        self._pool_path = None

    # ----- connection pool -------------------------------------------------
    def _create_connection(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        conn = sqlite3.connect(path, timeout=10, check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 10000")
        return conn

    def _close_pool(self):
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
        with self._state_lock:
            path = self.db_path
            if self._pool_path != path:
                self._close_pool()
                self._pool = queue.Queue(maxsize=self.pool_size)
                self._pool_path = path
            pool = self._pool
        try:
            return pool.get_nowait(), path
        except queue.Empty:
            pass
        try:
            return self._create_connection(path), path
        except (sqlite3.Error, OSError) as exc:
            log_error("database_connect", str(exc))
            raise DatabaseError(f"Cannot connect to the database: {exc}") from exc

    def _release(self, conn, path):
        with self._state_lock:
            if path == self._pool_path and not self._pool.full():
                try:
                    self._pool.put_nowait(conn)
                    return
                except queue.Full:
                    pass
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @contextlib.contextmanager
    def connection(self):
        """Borrow a pooled connection and return it afterwards."""
        conn, path = self._acquire()
        try:
            yield conn
        finally:
            self._release(conn, path)

    # ----- public API ------------------------------------------------------
    def test_connection(self) -> bool:
        """Open a new connection to the current db_path and run a trivial query."""
        conn = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.db_path)), exist_ok=True)
            conn = sqlite3.connect(self.db_path, timeout=10)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("database_connection", str(exc))
            return False
        finally:
            if conn is not None:
                conn.close()

    def execute_query(self, sql, params=()) -> list:
        """Run a SELECT statement and return rows as dictionaries."""
        try:
            with self.connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except (sqlite3.Error, OSError) as exc:
            log_error("database_query", str(exc))
            raise DatabaseError(f"Database query failed: {exc}") from exc

    def execute_update(self, sql, params=()) -> int:
        """Run an INSERT/UPDATE/DELETE statement in autocommit mode; returns the affected row count."""
        with self._write_lock:
            try:
                with self.connection() as conn:
                    return conn.execute(sql, tuple(params)).rowcount
            except (sqlite3.Error, OSError) as exc:
                log_error("database_update", str(exc))
                raise DatabaseError(f"Database update failed: {exc}") from exc

    @contextlib.contextmanager
    def transaction(self):
        """Atomic transaction. Commits on success, rolls back and re-raises on any exception."""
        with self._write_lock:
            with self.connection() as conn:
                try:
                    conn.execute("BEGIN IMMEDIATE")
                except sqlite3.Error as exc:
                    log_error("database_transaction", str(exc))
                    raise DatabaseError(f"Cannot start transaction: {exc}") from exc
                try:
                    yield conn
                except BaseException:
                    if conn.in_transaction:
                        conn.execute("ROLLBACK")
                    raise
                else:
                    conn.execute("COMMIT")

    def get_table_structure(self) -> dict:
        """Return {table: [column info dicts]} for the PRD tables."""
        result = {}
        for table in TABLE_NAMES:
            try:
                result[table] = self.execute_query(f"PRAGMA table_info({table})")
            except DatabaseError:
                result[table] = []
        return result

    def table_status(self) -> dict:
        """Return {table: row count or None if the table is not accessible}."""
        status = {}
        for table in TABLE_NAMES:
            try:
                status[table] = int(self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")[0]["c"])
            except (DatabaseError, IndexError, KeyError):
                status[table] = None
        return status


db_manager = DatabaseManager(DB_PATH)


def init_database(db_path=None, verbose=True) -> bool:
    """Create the PRD tables if missing and ensure the default administrator exists."""
    ensure_directories()
    if db_path:
        db_manager.db_path = db_path
    if not db_manager.test_connection():
        if verbose:
            print(f"[DB] Connection FAILED: cannot open database '{db_manager.db_path}'.")
        return False
    try:
        with db_manager.transaction() as conn:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone()
            if exists is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
    except Exception as exc:  # any failure must not crash the program
        log_error("database_init", str(exc))
        if verbose:
            print(f"[DB] Initialisation FAILED: {exc}")
        return False

    if verbose:
        print(f"[DB] Connection OK (SQLite file: {db_manager.db_path})")
        structure = db_manager.get_table_structure()
        status = db_manager.table_status()
        for table in TABLE_NAMES:
            accessible = "accessible" if status.get(table) is not None else "NOT accessible"
            print(f"[DB] Table '{table}': {accessible}, rows={status.get(table)}")
            for column in structure.get(table, []):
                print(f"       - {column['name']} {column['type']}{' PRIMARY KEY' if column['pk'] else ''}")
    log_system_event("database_init", f"database={db_manager.db_path}")
    return True


init_database(verbose=False)
