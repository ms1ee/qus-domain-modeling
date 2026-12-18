"""SQLite data access layer: connection pool, transactions, schema creation and status reporting."""
import os
import queue
import sqlite3
import threading
from contextlib import contextmanager

from config.database_mode import db_mode_manager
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

TABLE_NAMES = ("user", "book", "user_book")
DB_UNAVAILABLE_MESSAGE = "The database is currently unavailable. Please try again later."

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
        NumStorage INTEGER DEFAULT 0 CHECK (NumStorage >= 0),
        NumCanBorrow INTEGER DEFAULT 0 CHECK (NumCanBorrow >= 0),
        NumBookinged INTEGER DEFAULT 0 CHECK (NumBookinged >= 0),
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
        BorrowState INTEGER DEFAULT 0 CHECK (BorrowState IN (0, 1)),
        BookingState INTEGER DEFAULT 0 CHECK (BookingState >= 0),
        CreateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UpdateTime TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_user_book_student ON user_book (StudentId, BorrowState)",
    "CREATE INDEX IF NOT EXISTS idx_user_book_book ON user_book (BookId, BorrowState)",
)

_DB_ERRORS = (sqlite3.Error, OSError, queue.Empty)


class DatabaseError(Exception):
    """Raised when a database operation fails. The message is safe to show to users."""


class DatabaseManager:
    """Thread-safe SQLite access with a connection pool and transactions."""

    def __init__(self, db_path):
        self.db_path = db_path
        self._pool = queue.Queue()
        self._pool_lock = threading.Lock()
        self._write_lock = threading.RLock()
        self._local = threading.local()
        self._created = 0
        self._pool_path = None
        self._schema_ready = False

    # ----- connection handling -------------------------------------------
    def _open_connection(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        conn = sqlite3.connect(path, timeout=DB_TIMEOUT_SECONDS,
                               check_same_thread=False, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute(f"PRAGMA busy_timeout = {int(DB_TIMEOUT_SECONDS * 1000)}")
        return conn

    @staticmethod
    def _close_quietly(conn):
        try:
            conn.close()
        except sqlite3.Error:
            pass

    @staticmethod
    def _safe_rollback(conn):
        try:
            conn.execute("ROLLBACK")
        except sqlite3.Error:
            pass

    def _apply_schema(self, conn):
        conn.execute("BEGIN IMMEDIATE")
        try:
            for statement in SCHEMA_STATEMENTS:
                conn.execute(statement)
            admin_count = conn.execute(
                "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
            if admin_count == 0 and conn.execute(
                    "SELECT 1 FROM user WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)).fetchone() is None:
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME,
                     encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)))
                log_system_event("init", f"Default administrator '{DEFAULT_ADMIN_ID}' created. "
                                         "Change its password after the first login.")
            conn.execute("COMMIT")
        except BaseException:
            self._safe_rollback(conn)
            raise

    def _sync_path_locked(self):
        """Reset the pool if db_path changed. Caller must hold _pool_lock."""
        if self._pool_path != self.db_path:
            self._drain_locked()
            self._pool_path = self.db_path
            self._schema_ready = False

    def _drain_locked(self):
        while True:
            try:
                _path, conn = self._pool.get_nowait()
            except queue.Empty:
                break
            self._close_quietly(conn)
            self._created -= 1

    def _open_pooled_locked(self):
        path = self._pool_path
        conn = self._open_connection(path)
        try:
            if not self._schema_ready:
                self._apply_schema(conn)
                self._schema_ready = True
        except BaseException:
            self._close_quietly(conn)
            raise
        return (path, conn)

    def _acquire(self):
        with self._pool_lock:
            self._sync_path_locked()
            try:
                return self._pool.get_nowait()
            except queue.Empty:
                pass
            if self._created < DB_POOL_SIZE:
                self._created += 1
                try:
                    return self._open_pooled_locked()
                except BaseException:
                    self._created -= 1
                    raise
        return self._pool.get(timeout=DB_TIMEOUT_SECONDS)

    def _release(self, item):
        path, conn = item
        with self._pool_lock:
            if path == self._pool_path:
                self._pool.put(item)
                return
            self._close_quietly(conn)
            self._created = max(self._created - 1, 0)

    @contextmanager
    def _connection(self):
        item = self._acquire()
        try:
            yield item[1]
        finally:
            self._release(item)

    def _current_transaction(self):
        return getattr(self._local, "conn", None)

    # ----- public API ----------------------------------------------------
    def execute_query(self, sql, params=()):
        """Run a SELECT and return a list of dicts keyed by column name."""
        try:
            tx_conn = self._current_transaction()
            if tx_conn is not None:
                rows = tx_conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
            with self._connection() as conn:
                rows = conn.execute(sql, tuple(params)).fetchall()
                return [dict(row) for row in rows]
        except _DB_ERRORS as exc:
            log_error("database_query", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError(DB_UNAVAILABLE_MESSAGE) from exc

    def execute_update(self, sql, params=()):
        """Run an INSERT/UPDATE/DELETE in its own transaction. Returns the affected row count."""
        try:
            tx_conn = self._current_transaction()
            if tx_conn is not None:
                return tx_conn.execute(sql, tuple(params)).rowcount
            with self._write_lock:
                with self._connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    try:
                        rowcount = conn.execute(sql, tuple(params)).rowcount
                        conn.execute("COMMIT")
                    except BaseException:
                        self._safe_rollback(conn)
                        raise
                    return rowcount
        except _DB_ERRORS as exc:
            log_error("database_update", f"{exc} | sql={sql.strip()[:200]}")
            raise DatabaseError(DB_UNAVAILABLE_MESSAGE) from exc

    @contextmanager
    def transaction(self):
        """Context manager yielding a connection inside one ACID transaction.

        Nested use in the same thread reuses the outer transaction.
        """
        existing = self._current_transaction()
        if existing is not None:
            yield existing
            return
        try:
            with self._write_lock:
                with self._connection() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    self._local.conn = conn
                    try:
                        yield conn
                        conn.execute("COMMIT")
                    except BaseException:
                        self._safe_rollback(conn)
                        raise
                    finally:
                        self._local.conn = None
        except _DB_ERRORS as exc:
            log_error("database_transaction", str(exc))
            raise DatabaseError(DB_UNAVAILABLE_MESSAGE) from exc

    def ensure_schema(self):
        """Make sure the PRD tables exist (applied automatically on first connection)."""
        try:
            with self._connection():
                pass
        except _DB_ERRORS as exc:
            log_error("ensure_schema", str(exc))
            raise DatabaseError(DB_UNAVAILABLE_MESSAGE) from exc
        return True

    def count_rows(self, table):
        if table not in TABLE_NAMES:
            raise ValueError("Unknown table")
        rows = self.execute_query(f"SELECT COUNT(*) AS c FROM {table}")
        return rows[0]["c"]

    def get_table_structure(self, table):
        if table not in TABLE_NAMES:
            raise ValueError("Unknown table")
        return self.execute_query(f"PRAGMA table_info({table})")

    def test_connection(self):
        """Open a new connection to db_path and run a trivial query."""
        conn = None
        try:
            conn = sqlite3.connect(self.db_path, timeout=DB_TIMEOUT_SECONDS)
            conn.execute("SELECT 1").fetchone()
            return True
        except (sqlite3.Error, OSError) as exc:
            log_error("connection_test", str(exc))
            return False
        finally:
            if conn is not None:
                self._close_quietly(conn)

    def backup_to(self, dest_path):
        """Copy the live database to dest_path with SQLite's online backup API."""
        source = self._open_connection(self.db_path)
        target = sqlite3.connect(dest_path)
        try:
            source.backup(target)
        finally:
            self._close_quietly(target)
            self._close_quietly(source)

    def restore_from(self, source_path):
        """Overwrite the live database with the contents of a backup file."""
        source = sqlite3.connect(source_path)
        target = self._open_connection(self.db_path)
        try:
            with self._write_lock:
                source.backup(target)
        finally:
            self._close_quietly(source)
            self._close_quietly(target)

    def close_all(self):
        """Close all pooled connections (called on shutdown)."""
        with self._pool_lock:
            self._drain_locked()


db_manager = DatabaseManager(FILE_PATHS["db_file"])


def init_database(verbose=True):
    """Check the connection, create the PRD tables if missing and optionally report status."""
    mode = db_mode_manager.select_database_mode(prefer_sqlite=True)
    if verbose:
        print(f"Database mode : {mode}")
        print(f"Database file : {db_manager.db_path}")
    if not db_manager.test_connection():
        if verbose:
            print("Database connection status: FAILED. Check the database path and permissions.")
        log_error("init_database", f"Connection failed for {db_manager.db_path}")
        return False
    try:
        db_manager.ensure_schema()
        counts = {table: db_manager.count_rows(table) for table in TABLE_NAMES}
    except DatabaseError as exc:
        if verbose:
            print(f"Database initialization failed: {exc}")
        return False
    if verbose:
        print("Database connection status: OK")
        for table in TABLE_NAMES:
            print(f"\nTable '{table}' ({counts[table]} rows):")
            for column in db_manager.get_table_structure(table):
                flags = []
                if column["pk"]:
                    flags.append("PRIMARY KEY")
                if column["notnull"]:
                    flags.append("NOT NULL")
                column_type = column["type"] or "TEXT"
                print(f"  - {column['name']:<14} {column_type:<14} {' '.join(flags)}")
        print()
    log_system_event("init_database", "Database connection verified and schema ready")
    return True


try:
    init_database(verbose=False)
except Exception:  # keep module import safe even if the database is unavailable
    pass
